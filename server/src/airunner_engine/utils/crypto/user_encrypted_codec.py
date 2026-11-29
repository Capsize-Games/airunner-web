"""Serialization and Fernet helpers for ``UserEncryptedText``.

Split out of ``user_encrypted_type`` so the column type stays a
thin SQLAlchemy adapter. Everything here is pure: no key lookup,
no logging, no context state. The type module re-exports the
private names below so existing imports keep working.
"""

from __future__ import annotations

import json

from cryptography.fernet import Fernet

from airunner_engine.utils.crypto.data_encryption import (
    DataEncryptionError,
)

_FERNET_PREFIX = b"gAAAAA"

# Non-printable marker prefixed to JSON-serialized values before
# encryption. This distinguishes JSON payloads from plain strings
# without content-sniffing (which would corrupt strings that
# happen to look like JSON, e.g. the literal message "[1,2,3]").
# The marker is part of the plaintext (encrypted with the rest),
# so it only matters after decryption. NUL+chr(1) ensures it
# never collides with real user text.
_JSON_MARKER = b"\x00\x01JSON"
_JSON_MARKER_TEXT = "\x00\x01JSON"


def _looks_encrypted(raw: bytes) -> bool:
    """Return True when *raw* starts with the Fernet prefix."""
    return raw.startswith(_FERNET_PREFIX)


def _serialize(value: object) -> bytes:
    """Convert *value* to bytes for encryption.

    Strings are encoded directly. Dicts/lists are JSON-serialized
    and prefixed with ``_JSON_MARKER`` so the round-trip is exact.
    """
    if isinstance(value, str):
        return value.encode("utf-8")
    payload = json.dumps(value, default=str).encode("utf-8")
    return _JSON_MARKER + payload


def _deserialize(raw: str) -> object:
    """Convert decrypted text back to the original value.

    Marker-prefixed plaintext is parsed as JSON; anything else is
    returned as the raw string.
    """
    if raw.startswith(_JSON_MARKER_TEXT):
        try:
            return json.loads(raw[len(_JSON_MARKER_TEXT):])
        except (json.JSONDecodeError, TypeError):
            return raw
    return raw


def encrypt_with_key(plaintext: bytes, key_bytes: bytes) -> bytes:
    """Encrypt *plaintext* with a valid Fernet *key_bytes*.

    *key_bytes* is already a Fernet key (as returned by
    ``Fernet.generate_key()``); it is never re-encoded.
    """
    try:
        return Fernet(key_bytes).encrypt(plaintext)
    except Exception as exc:
        raise DataEncryptionError(
            "Encryption with user DEK failed"
        ) from exc


def decrypt_with_key(ciphertext: bytes, key_bytes: bytes) -> bytes:
    """Decrypt *ciphertext* with a valid Fernet *key_bytes*.

    *key_bytes* is already a Fernet key (as returned by
    ``Fernet.generate_key()``); it is never re-encoded.
    """
    try:
        return Fernet(key_bytes).decrypt(ciphertext)
    except Exception as exc:
        raise DataEncryptionError(
            "Decryption with user DEK failed"
        ) from exc


__all__ = [
    "_FERNET_PREFIX",
    "_JSON_MARKER",
    "_deserialize",
    "_looks_encrypted",
    "_serialize",
    "decrypt_with_key",
    "encrypt_with_key",
]
