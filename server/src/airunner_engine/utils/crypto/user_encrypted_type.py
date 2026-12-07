"""SQLAlchemy TypeDecorator for per-user-key AEAD encryption.

Columns declared with ``UserEncryptedText`` store data encrypted
with an HKDF-SHA256-derived AES-256-GCM subkey from the user's DEK
(``air2:`` prefix), optionally bound to a column ``aad_context``.

Writes fail closed without a DEK whenever a global keyring or the
Local Node offline gate is active. Reads accept v2 AES-256-GCM and
legacy Fernet tokens (DEK first, then logged legacy global/edge
fallback). Non-empty unencrypted values fail closed by default unless
``AIRUNNER_ALLOW_LEGACY_PLAINTEXT_READ=1`` is explicitly opted in.
"""

from __future__ import annotations

import os
from typing import NoReturn

from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator

from airunner_engine.conf.env_flags import is_offline_mode
from airunner_engine.settings import AIRUNNER_LOG_LEVEL
from airunner_engine.utils.application.get_logger import get_logger
from airunner_engine.utils.crypto.data_encryption import (
    DataEncryptionError,
    Keyring,
    decrypt_bytes,
    get_edge_keyring,
    get_keyring,
)
from airunner_engine.utils.crypto.dek_cache import get_user_dek
from airunner_engine.utils.crypto.user_encrypted_codec import (
    AEAD_V2_PREFIX,
    _FERNET_PREFIX,
    _JSON_MARKER,
    _deserialize,
    _looks_encrypted,
    _serialize,
    decrypt_with_key,
    encrypt_with_key,
)

logger = get_logger(__name__, AIRUNNER_LOG_LEVEL)

_LEGACY_PLAINTEXT_ENV = "AIRUNNER_ALLOW_LEGACY_PLAINTEXT_READ"

_NO_DEK_GLOBAL_MSG = (
    "UserEncryptedText: no per-user DEK in context; refusing to write "
    "with the global keyring. Ensure a DEK is active (dek_scope / "
    "ws_dek_scope) before writing to an encrypted column."
)
_NO_DEK_LOCAL_MSG = (
    "UserEncryptedText: local node is locked — no per-user DEK in "
    "context; refusing to write. Unlock with the client-held secret."
)
_NO_KEY_MSG = (
    "UserEncryptedText: no per-user DEK, no global keyring, and no "
    "persistent edge key — cannot encrypt."
)


def _legacy_plaintext_allowed() -> bool:
    """Return True only when legacy plaintext reads are opted in."""
    raw = os.environ.get(_LEGACY_PLAINTEXT_ENV, "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


class UserEncryptedText(TypeDecorator):
    """Transparent per-user-key AEAD-encrypted Text column."""

    impl = Text
    cache_ok = True

    def __init__(self, aad_context: str = "") -> None:
        super().__init__()
        self._aad_context = aad_context
        self._aad = aad_context.encode("utf-8") if aad_context else b""

    def process_bind_param(
        self, value: object, dialect: object
    ) -> str | None:
        """Encrypt before writing to DB (per-user DEK)."""
        if value is None:
            return None
        plaintext = _serialize(value)
        if not plaintext:
            return ""
        dek = get_user_dek()
        if dek is None:
            return self._write_without_dek(plaintext)
        return self._encrypt_or_raise(plaintext, dek, "DEK")

    def _encrypt_or_raise(
        self, plaintext: bytes, key: bytes, label: str
    ) -> str:
        """Encrypt with *key*; log and re-raise on failure."""
        try:
            token = encrypt_with_key(plaintext, key, aad=self._aad)
            return token.decode("utf-8")
        except DataEncryptionError:
            logger.exception(
                "UserEncryptedText: encrypt with %s failed", label
            )
            raise

    def _write_without_dek(self, plaintext: bytes) -> str:
        """Write with no DEK: fail closed, or use the edge key."""
        if is_offline_mode():
            raise DataEncryptionError(_NO_DEK_LOCAL_MSG)
        if get_keyring(required=False) is not None:
            raise DataEncryptionError(_NO_DEK_GLOBAL_MSG)
        edge_keyring = get_edge_keyring()
        if edge_keyring is None:
            raise DataEncryptionError(_NO_KEY_MSG)
        return self._encrypt_with_edge_key(plaintext, edge_keyring)

    def _encrypt_with_edge_key(
        self, plaintext: bytes, edge_keyring: Keyring
    ) -> str:
        """Encrypt with the edge key; warn on every write."""
        stored = self._encrypt_or_raise(
            plaintext, edge_keyring.encrypt_key, "edge key"
        )
        logger.warning(
            "UserEncryptedText: wrote with single-tenant edge key "
            "(no per-user DEK, no global keyring)"
        )
        return stored

    def process_result_value(
        self, value: str | None, dialect: object
    ) -> object:
        """Decrypt after reading from DB; fail closed."""
        if value is None or value == "":
            return value
        raw = value.encode("utf-8")
        if not _looks_encrypted(raw):
            return self._handle_plaintext_read(value)
        decrypted = self._try_dek_decrypt(raw)
        if decrypted is None:
            decrypted = self._legacy_decrypt(raw)
        if decrypted is not None:
            return _deserialize(decrypted)
        return self._raise_undecryptable(len(raw))

    def _handle_plaintext_read(self, value: str) -> object:
        """Reject unencrypted values unless migration opt-in is set."""
        if _legacy_plaintext_allowed():
            logger.warning(
                "UserEncryptedText: legacy plaintext read allowed "
                "via %s (aad=%s)",
                _LEGACY_PLAINTEXT_ENV,
                self._aad_context or "default",
            )
            return _deserialize(value)
        logger.error(
            "UserEncryptedText: refused unencrypted value (len=%d)",
            len(value),
        )
        raise DataEncryptionError(
            "UserEncryptedText: stored value is not encrypted "
            "(refusing plaintext downgrade)"
        )

    def _try_dek_decrypt(self, raw: bytes) -> str | None:
        """Decrypt with the per-request DEK, or return None."""
        dek = get_user_dek()
        if dek is None:
            return None
        try:
            return decrypt_with_key(
                raw, dek, aad=self._aad
            ).decode("utf-8")
        except DataEncryptionError:
            return None

    def _raise_undecryptable(self, length: int) -> NoReturn:
        """Log state/length only and raise for undecryptable rows."""
        logger.error(
            "UserEncryptedText: unable to decrypt ciphertext (len=%d)",
            length,
        )
        raise DataEncryptionError(
            "UserEncryptedText: unable to decrypt stored value — "
            "no DEK in context and no global keyring is configured. "
            "The user may need to re-authenticate."
        )

    def _legacy_decrypt(self, raw: bytes) -> str | None:
        """Decrypt a legacy row: global keyring, then edge key."""
        decrypted = self._try_global_decrypt(raw)
        if decrypted is not None:
            return decrypted
        return self._try_edge_decrypt(raw)

    def _try_global_decrypt(self, raw: bytes) -> str | None:
        """Decrypt via the global keyring; warn on success."""
        if get_keyring(required=False) is None:
            return None
        try:
            decrypted = decrypt_bytes(
                raw, aad=self._aad
            ).decode("utf-8")
        except DataEncryptionError:
            return None
        logger.warning(
            "UserEncryptedText: legacy read via global keyring"
        )
        return decrypted

    def _try_edge_decrypt(self, raw: bytes) -> str | None:
        """Decrypt via the edge key; warn on success."""
        edge_keyring = get_edge_keyring()
        if edge_keyring is None:
            return None
        try:
            token = decrypt_with_key(
                raw, edge_keyring.encrypt_key, aad=self._aad
            )
            decrypted = token.decode("utf-8")
        except DataEncryptionError:
            return None
        logger.warning("UserEncryptedText: legacy read via edge key")
        return decrypted

    @staticmethod
    def _encrypt_with_key(
        plaintext: bytes, key: bytes, aad: bytes = b""
    ) -> bytes:
        """Encrypt with a DEK (see codec module)."""
        return encrypt_with_key(plaintext, key, aad=aad)

    @staticmethod
    def _decrypt_with_key(
        ciphertext: bytes, key: bytes, aad: bytes = b""
    ) -> bytes:
        """Decrypt with a DEK (see codec module)."""
        return decrypt_with_key(ciphertext, key, aad=aad)


__all__ = [
    "AEAD_V2_PREFIX",
    "_FERNET_PREFIX",
    "_JSON_MARKER",
    "UserEncryptedText",
    "_deserialize",
    "_looks_encrypted",
    "_serialize",
]
