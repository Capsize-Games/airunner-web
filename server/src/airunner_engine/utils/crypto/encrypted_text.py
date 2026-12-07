"""SQLAlchemy TypeDecorator for server-key AEAD encryption.

Intended for tables accessed by background daemons or services when no
per-user DEK is active (e.g. Web Push subscription auth secrets and
public-schema gateway audit logs).  Uses ``AIRUNNER_DATA_ENCRYPTION_KEYS``
when configured, falling back to the persistent owner-only edge key on
single-tenant nodes.  Writes produce ``air2:`` HKDF + AES-256-GCM;
reads accept ``air2:`` and legacy Fernet tokens and refuse plaintext
downgrade unless ``AIRUNNER_ALLOW_LEGACY_PLAINTEXT_READ=1``.
"""

from __future__ import annotations

import os

from sqlalchemy import Text
from sqlalchemy.types import TypeDecorator

from airunner_engine.settings import AIRUNNER_LOG_LEVEL
from airunner_engine.utils.application.get_logger import get_logger
from airunner_engine.utils.crypto.data_encryption import (
    DataEncryptionError,
    decrypt_bytes,
    encrypt_bytes,
    get_edge_keyring,
    get_keyring,
)
from airunner_engine.utils.crypto.user_encrypted_codec import (
    _deserialize,
    _looks_encrypted,
    _serialize,
    decrypt_with_key,
    encrypt_with_key,
)

logger = get_logger(__name__, AIRUNNER_LOG_LEVEL)
_LEGACY_PLAINTEXT_ENV = "AIRUNNER_ALLOW_LEGACY_PLAINTEXT_READ"


def _legacy_plaintext_allowed() -> bool:
    """Return True only when legacy plaintext reads are opted in."""
    raw = os.environ.get(_LEGACY_PLAINTEXT_ENV, "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


class EncryptedText(TypeDecorator):
    """Transparent server/edge-key AEAD-encrypted Text column."""

    impl = Text
    cache_ok = True

    def __init__(self, aad_context: str = "") -> None:
        super().__init__()
        self._aad_context = aad_context
        self._aad = aad_context.encode("utf-8") if aad_context else b""

    def process_bind_param(
        self, value: object, dialect: object
    ) -> str | None:
        """Encrypt *value* with the server keyring or persistent edge key."""
        if value is None:
            return None
        plaintext = _serialize(value)
        if not plaintext:
            return ""
        if get_keyring(required=False) is not None:
            return encrypt_bytes(plaintext, aad=self._aad).decode("utf-8")
        edge_keyring = get_edge_keyring()
        if edge_keyring is not None:
            return encrypt_with_key(
                plaintext, edge_keyring.encrypt_key, aad=self._aad
            ).decode("utf-8")
        raise DataEncryptionError(
            "EncryptedText: no server keyring and no persistent edge key"
        )

    def _decrypt_token(self, raw: bytes) -> str:
        """Decrypt *raw* via server keyring, then edge key."""
        if get_keyring(required=False) is not None:
            try:
                return decrypt_bytes(raw, aad=self._aad).decode("utf-8")
            except DataEncryptionError:
                pass
        edge_keyring = get_edge_keyring()
        if edge_keyring is not None:
            try:
                return decrypt_with_key(
                    raw, edge_keyring.encrypt_key, aad=self._aad
                ).decode("utf-8")
            except DataEncryptionError:
                pass
        raise DataEncryptionError(
            "EncryptedText: unable to decrypt stored value"
        )

    def process_result_value(
        self, value: str | None, dialect: object
    ) -> object:
        """Decrypt after reading from DB; fail closed on plaintext."""
        if value is None or value == "":
            return value
        raw = value.encode("utf-8")
        if not _looks_encrypted(raw):
            if _legacy_plaintext_allowed():
                return _deserialize(value)
            raise DataEncryptionError(
                "EncryptedText: stored value is not encrypted "
                "(refusing plaintext downgrade)"
            )
        return _deserialize(self._decrypt_token(raw))


__all__ = ["EncryptedText"]
