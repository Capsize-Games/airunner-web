"""SQLAlchemy TypeDecorator for per-user-key encryption.

Columns declared with ``UserEncryptedText`` store data encrypted
with the user's Data Encryption Key (DEK), managed by
:mod:`airunner_engine.utils.crypto.user_envelope`. Serialization
and Fernet primitives live in ``user_encrypted_codec``.

Writes never use the global keyring: with a global keyring
configured (multi-tenant) a write without a DEK fails closed.
The only non-DEK write path is the persistent edge key, used
solely when no global keyring is configured (single-tenant
desktop); every such write is logged. Behind the Local Node
gate (A3) even that path is removed: a write without a DEK
fails closed, so a locked node never stores account data
under the global or edge key. Reads fall back to the global
keyring, then the edge key, for legacy rows not yet
re-encrypted; every legacy read is logged, and the row is
re-encrypted under the DEK on its next write.
"""

from __future__ import annotations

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
    _FERNET_PREFIX,
    _JSON_MARKER,
    _deserialize,
    _looks_encrypted,
    _serialize,
    decrypt_with_key,
    encrypt_with_key,
)

logger = get_logger(__name__, AIRUNNER_LOG_LEVEL)

_NO_DEK_GLOBAL_MSG = (
    "UserEncryptedText: no per-user DEK in context; "
    "refusing to write with the global keyring. The "
    "caller must ensure a DEK is active (via dek_scope "
    "or ws_dek_scope) before writing to an encrypted "
    "column."
)

_NO_DEK_LOCAL_MSG = (
    "UserEncryptedText: local node is locked — no per-user "
    "DEK in context; refusing to write. The local node has "
    "no global-key or edge-key fallback for account data; "
    "unlock with the client-held unlock secret first."
)

_NO_KEY_MSG = (
    "UserEncryptedText: no per-user DEK, no global keyring, "
    "and no persistent edge key — cannot encrypt. The "
    "caller must ensure a DEK is active (via dek_scope or "
    "ws_dek_scope) before writing to an encrypted column."
)


class UserEncryptedText(TypeDecorator):
    """Transparent per-user-key encrypted Text column.

    On write: per-request DEK only, failing closed when a global
    keyring is configured and no DEK is active, and always on
    the Local Node gate; edge key only when no global keyring
    exists and the gate is off. On read: DEK first, then the
    logged legacy path (global keyring, then edge key); confirmed
    ciphertext no key can decrypt raises instead of returning
    raw ciphertext as if it were valid data.
    """

    impl = Text
    cache_ok = True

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
            token = encrypt_with_key(plaintext, key)
            return token.decode("utf-8")
        except DataEncryptionError:
            logger.exception(
                "UserEncryptedText: encrypt with %s failed", label
            )
            raise

    def _write_without_dek(self, plaintext: bytes) -> str:
        """Write with no DEK: fail closed, or use the edge key.

        A configured global keyring marks a multi-tenant
        deployment, where user data must never be stored under
        the shared key (nor fall through to the edge key). With
        the Local Node gate engaged, locked writes fail closed.
        """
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
            "UserEncryptedText: wrote with the single-tenant "
            "edge key (no per-user DEK, no global keyring); "
            "row is not encrypted under a per-user DEK"
        )
        return stored

    def process_result_value(
        self, value: str | None, dialect: object
    ) -> object:
        """Decrypt after reading from DB; fail closed."""
        if value is None:
            return None
        raw = value.encode("utf-8")
        if not _looks_encrypted(raw):
            return _deserialize(value)
        decrypted = self._try_dek_decrypt(raw)
        if decrypted is None:
            decrypted = self._legacy_decrypt(raw)
        if decrypted is not None:
            return _deserialize(decrypted)
        return self._raise_undecryptable(raw)

    def _try_dek_decrypt(self, raw: bytes) -> str | None:
        """Decrypt with the per-request DEK, or return None."""
        dek = get_user_dek()
        if dek is None:
            return None
        try:
            return decrypt_with_key(raw, dek).decode("utf-8")
        except DataEncryptionError:
            # Not encrypted with this DEK; try the legacy path.
            return None

    def _raise_undecryptable(self, raw: bytes) -> NoReturn:
        """Log and raise for ciphertext no key can decrypt."""
        logger.error(
            "UserEncryptedText: confirmed ciphertext but no DEK, "
            "no global keyring, and no edge key configured; "
            "raising DataEncryptionError "
            "(value length=%d, prefix=%s)",
            len(raw),
            raw[:20],
        )
        raise DataEncryptionError(
            "UserEncryptedText: unable to decrypt stored value — "
            "no DEK in context and no global keyring is configured. "
            "The user may need to re-authenticate."
        )

    def _legacy_decrypt(self, raw: bytes) -> str | None:
        """Decrypt a legacy row: global keyring, then edge key.

        Read-only migration path; every successful legacy read
        is logged so un-migrated rows stay visible.
        """
        decrypted = self._try_global_decrypt(raw)
        if decrypted is not None:
            return decrypted
        return self._try_edge_decrypt(raw)

    def _try_global_decrypt(self, raw: bytes) -> str | None:
        """Decrypt via the global keyring; warn on success."""
        if get_keyring(required=False) is None:
            return None
        try:
            decrypted = decrypt_bytes(raw).decode("utf-8")
        except DataEncryptionError:
            return None
        logger.warning(
            "UserEncryptedText: legacy read via global "
            "keyring; row is not encrypted under a "
            "per-user DEK"
        )
        return decrypted

    def _try_edge_decrypt(self, raw: bytes) -> str | None:
        """Decrypt via the edge key; warn on success."""
        edge_keyring = get_edge_keyring()
        if edge_keyring is None:
            return None
        try:
            token = decrypt_with_key(raw, edge_keyring.encrypt_key)
            decrypted = token.decode("utf-8")
        except DataEncryptionError:
            return None
        logger.warning(
            "UserEncryptedText: legacy read via edge key; "
            "row is not encrypted under a per-user DEK"
        )
        return decrypted

    @staticmethod
    def _encrypt_with_key(plaintext: bytes, key: bytes) -> bytes:
        """Encrypt with a Fernet key (see codec module)."""
        return encrypt_with_key(plaintext, key)

    @staticmethod
    def _decrypt_with_key(ciphertext: bytes, key: bytes) -> bytes:
        """Decrypt with a Fernet key (see codec module)."""
        return decrypt_with_key(ciphertext, key)


__all__ = [
    "_FERNET_PREFIX",
    "_JSON_MARKER",
    "UserEncryptedText",
    "_deserialize",
    "_looks_encrypted",
    "_serialize",
]
