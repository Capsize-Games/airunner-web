"""User-controlled key envelope — DEK wrapping with Argon2id KEK.

Each user gets a random 256-bit Data Encryption Key (DEK), stored as
a 44-byte URL-safe base64 key (matching legacy Fernet key shape while
providing 256 bits of master key entropy for HKDF-SHA256 subkeys).
New wraps use HKDF-SHA256 + AES-256-GCM (``air2:`` prefix); unwrapping
accepts both v2 AEAD and legacy Fernet wraps seamlessly.
"""

from __future__ import annotations

import base64
import os

from argon2.low_level import Type, hash_secret_raw
from cryptography.fernet import Fernet, InvalidToken

from airunner_engine.utils.crypto.aead import (
    PURPOSE_DEK_WRAP,
    aead_decrypt,
    aead_encrypt,
    is_aead_v2,
)


class EnvelopeError(RuntimeError):
    """Raised when a key-envelope operation fails."""


# Argon2id parameters — stored per-account for independent upgrades.
DEFAULT_KDF_PARAMS: dict = {
    "time_cost": 3,
    "memory_cost": 65536,
    "parallelism": 4,
}

_KEK_LENGTH = 32
_SALT_LENGTH = 16
_DEK_WRAP_AAD = b"airunner:dek-envelope:v2"


def generate_kdf_salt() -> bytes:
    """Return a fresh 16-byte random salt for KEK derivation."""
    return os.urandom(_SALT_LENGTH)


def encode_salt(salt: bytes) -> str:
    """Base64-encode a salt for storage in a text column."""
    return base64.b64encode(salt).decode("ascii")


def decode_salt(encoded: str) -> bytes:
    """Decode a base64-encoded salt back to bytes."""
    return base64.b64decode(encoded.encode("ascii"))


def derive_kek(
    password: str, salt: bytes, params: dict | None = None
) -> bytes:
    """Derive a 32-byte raw KEK from *password* using Argon2id."""
    if params is None:
        params = DEFAULT_KDF_PARAMS

    try:
        return hash_secret_raw(
            secret=password.encode("utf-8"),
            salt=salt,
            time_cost=int(params["time_cost"]),
            memory_cost=int(params["memory_cost"]),
            parallelism=int(params["parallelism"]),
            hash_len=_KEK_LENGTH,
            type=Type.ID,
        )
    except Exception as exc:
        raise EnvelopeError(
            f"KEK derivation failed: {exc}"
        ) from exc


def generate_dek() -> bytes:
    """Return a fresh 256-bit DEK encoded as 44 URL-safe base64 bytes.

    Callers pass this directly to ``wrap_dek``, ``dek_scope``, and
    ``UserEncryptedText`` without re-encoding; HKDF subkey derivation
    decodes the underlying 32 random bytes internally.
    """
    return base64.urlsafe_b64encode(os.urandom(_KEK_LENGTH))


def _kek_to_fernet(kek: bytes) -> Fernet:
    """Wrap raw 32-byte KEK into a legacy Fernet instance."""
    return Fernet(base64.urlsafe_b64encode(kek))


def wrap_dek(dek: bytes, kek: bytes) -> str:
    """Encrypt *dek* with *kek* using HKDF + AES-256-GCM."""
    if not isinstance(kek, (bytes, bytearray)) or len(kek) != _KEK_LENGTH:
        raise EnvelopeError("DEK wrapping failed: KEK must be 32 bytes")
    try:
        token = aead_encrypt(
            dek, bytes(kek), PURPOSE_DEK_WRAP, aad=_DEK_WRAP_AAD
        )
        return token.decode("ascii")
    except Exception as exc:
        raise EnvelopeError(f"DEK wrapping failed: {exc}") from exc


def unwrap_dek(wrapped: str, kek: bytes) -> bytes:
    """Decrypt *wrapped* (v2 AES-256-GCM or legacy Fernet) with *kek*."""
    try:
        raw = wrapped.encode("ascii")
    except UnicodeEncodeError as exc:
        raise EnvelopeError(
            f"DEK unwrapping failed: {exc}"
        ) from exc

    if is_aead_v2(raw):
        try:
            return aead_decrypt(
                raw, kek, PURPOSE_DEK_WRAP, aad=_DEK_WRAP_AAD
            )
        except ValueError as exc:
            raise EnvelopeError(
                "Failed to unwrap DEK — password is incorrect or "
                "wrapped key is corrupted"
            ) from exc

    try:
        return _kek_to_fernet(kek).decrypt(raw)
    except InvalidToken as exc:
        raise EnvelopeError(
            "Failed to unwrap DEK — password is incorrect or "
            "wrapped key is corrupted"
        ) from exc
    except Exception as exc:
        raise EnvelopeError(
            f"DEK unwrapping failed: {exc}"
        ) from exc


__all__ = [
    "DEFAULT_KDF_PARAMS",
    "EnvelopeError",
    "decode_salt",
    "derive_kek",
    "encode_salt",
    "generate_dek",
    "generate_kdf_salt",
    "unwrap_dek",
    "wrap_dek",
]
