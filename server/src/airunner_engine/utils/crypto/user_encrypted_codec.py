"""Serialization and AEAD helpers for ``UserEncryptedText``.

New writes use versioned HKDF-SHA256 + AES-256-GCM with optional AAD
binding (``air2:`` prefix). Reads accept both v2 AES-256-GCM tokens
and legacy Fernet (``gAAAAA``) tokens so existing rows remain readable
and upgrade transparently on next write or backfill.
"""

from __future__ import annotations

import json

from cryptography.fernet import Fernet

from airunner_engine.utils.crypto.aead import (
    AEAD_V2_PREFIX,
    PURPOSE_COLUMN_AEAD,
    aead_decrypt,
    aead_encrypt,
    is_aead_v2,
)
from airunner_engine.utils.crypto.data_encryption import (
    DataEncryptionError,
)

_FERNET_PREFIX = b"gAAAAA"

# Non-printable marker prefixed to JSON-serialized values before
# encryption. This distinguishes JSON payloads from plain strings
# without content-sniffing (which would corrupt strings that happen
# to look like JSON, e.g. the literal message "[1,2,3]").
_JSON_MARKER = b"\x00\x01JSON"
_JSON_MARKER_TEXT = "\x00\x01JSON"


def _looks_encrypted(raw: bytes) -> bool:
    """Return True when *raw* carries a recognized ciphertext prefix."""
    return is_aead_v2(raw) or raw.startswith(_FERNET_PREFIX)


def _serialize(value: object) -> bytes:
    """Convert *value* to bytes for encryption."""
    if isinstance(value, str):
        return value.encode("utf-8")
    payload = json.dumps(value, default=str).encode("utf-8")
    return _JSON_MARKER + payload


def _deserialize(raw: str) -> object:
    """Convert decrypted text back to the original value."""
    if raw.startswith(_JSON_MARKER_TEXT):
        try:
            return json.loads(raw[len(_JSON_MARKER_TEXT):])
        except (json.JSONDecodeError, TypeError):
            return raw
    return raw


def encrypt_with_key(
    plaintext: bytes,
    key_bytes: bytes,
    aad: bytes = b"",
) -> bytes:
    """Encrypt *plaintext* using HKDF + AES-256-GCM with *aad*."""
    try:
        return aead_encrypt(
            plaintext, key_bytes, PURPOSE_COLUMN_AEAD, aad=aad
        )
    except Exception as exc:
        raise DataEncryptionError(
            "Encryption with user DEK failed"
        ) from exc


def decrypt_with_key(
    ciphertext: bytes,
    key_bytes: bytes,
    aad: bytes = b"",
) -> bytes:
    """Decrypt a v2 AES-256-GCM or legacy Fernet ciphertext."""
    try:
        if is_aead_v2(ciphertext):
            return aead_decrypt(
                ciphertext, key_bytes, PURPOSE_COLUMN_AEAD, aad=aad
            )
        return Fernet(key_bytes).decrypt(ciphertext)
    except Exception as exc:
        raise DataEncryptionError(
            "Decryption with user DEK failed"
        ) from exc


__all__ = [
    "AEAD_V2_PREFIX",
    "_FERNET_PREFIX",
    "_JSON_MARKER",
    "_deserialize",
    "_looks_encrypted",
    "_serialize",
    "decrypt_with_key",
    "encrypt_with_key",
]
