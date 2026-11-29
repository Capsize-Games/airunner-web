"""Cryptographic helpers for random account recovery keys."""

from __future__ import annotations

import base64
import secrets

from airunner_engine.utils.crypto.user_envelope import (
    EnvelopeError,
    unwrap_dek,
    wrap_dek,
)

_PREFIX = "uwu-rk1."


def generate_recovery_key() -> str:
    """Return a 256-bit recovery secret in a versioned printable form."""
    encoded = base64.urlsafe_b64encode(secrets.token_bytes(32))
    return _PREFIX + encoded.rstrip(b"=").decode("ascii")


def _decode_recovery_key(value: str) -> bytes:
    """Validate and decode a canonical version-one recovery secret."""
    if not isinstance(value, str) or not value.startswith(_PREFIX):
        raise EnvelopeError("Invalid recovery key")
    encoded = value[len(_PREFIX):]
    if len(encoded) != 43:
        raise EnvelopeError("Invalid recovery key")
    try:
        secret = base64.b64decode(encoded + "=", altchars=b"-_", validate=True)
    except (ValueError, base64.binascii.Error) as exc:
        raise EnvelopeError("Invalid recovery key") from exc
    if base64.urlsafe_b64encode(secret).rstrip(b"=").decode() != encoded:
        raise EnvelopeError("Invalid recovery key")
    return secret


def wrap_dek_for_recovery(dek: bytes, recovery_key: str) -> str:
    """Encrypt the existing DEK under the high-entropy recovery secret."""
    return wrap_dek(dek, _decode_recovery_key(recovery_key))


def unwrap_dek_for_recovery(wrapped: str, recovery_key: str) -> bytes:
    """Decrypt a stored DEK wrapper using the supplied recovery secret."""
    return unwrap_dek(wrapped, _decode_recovery_key(recovery_key))


def create_recovery_envelope(dek: bytes) -> tuple[str, str]:
    """Create a one-time secret and its persisted encrypted DEK wrapper."""
    key = generate_recovery_key()
    return key, wrap_dek_for_recovery(dek, key)


__all__ = [
    "create_recovery_envelope",
    "generate_recovery_key",
    "unwrap_dek_for_recovery",
    "wrap_dek_for_recovery",
]
