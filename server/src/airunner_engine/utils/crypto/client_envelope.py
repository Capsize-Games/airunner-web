"""Client-held key envelope (A3) — DEK wrapped by device secrets.

Implements the client-held-keys contract: one per-user DEK
wrapped twice — under a
KEK derived (Argon2id) from the user's unlock secret, and under
a second, independent KEK derived from the recovery secret.
Each copy carries its own salt and KDF parameters. The unlock
secret is not the login credential; nothing here reads or writes
a database, so every function can run entirely on the user's
device (the Local Node process) as the contract requires.
"""

from __future__ import annotations

from dataclasses import dataclass

from airunner_engine.utils.crypto.user_envelope import (
    DEFAULT_KDF_PARAMS,
    EnvelopeError,
    decode_salt,
    derive_kek,
    encode_salt,
    generate_dek,
    generate_kdf_salt,
    unwrap_dek,
    wrap_dek,
)

KdfParams = dict[str, int]


@dataclass(frozen=True)
class WrappedDekCopy:
    """One wrapped DEK with the salt and params that re-derive it."""

    wrapped_dek: str
    kdf_salt: str
    kdf_params: KdfParams


@dataclass(frozen=True)
class ClientEnvelope:
    """The two persisted DEK copies of an A3 account."""

    unlock: WrappedDekCopy
    recovery: WrappedDekCopy


def _require_secret(secret: str, label: str) -> str:
    """Return *secret*; refuse an absent secret (fail closed)."""
    if not secret:
        raise EnvelopeError(f"{label} secret is required")
    return secret


def wrap_under_secret(
    dek: bytes, secret: str, params: KdfParams | None = None
) -> WrappedDekCopy:
    """Wrap *dek* under a KEK derived from *secret* (fresh salt)."""
    _require_secret(secret, "Wrapping")
    effective = dict(DEFAULT_KDF_PARAMS) if params is None else params
    salt = generate_kdf_salt()
    kek = derive_kek(secret, salt, effective)
    return WrappedDekCopy(
        wrapped_dek=wrap_dek(dek, kek),
        kdf_salt=encode_salt(salt),
        kdf_params=dict(effective),
    )


def unwrap_with_secret(copy: WrappedDekCopy, secret: str) -> bytes:
    """Unwrap one copy with *secret*; wrong secrets fail closed."""
    _require_secret(secret, "Unlock")
    try:
        salt = decode_salt(copy.kdf_salt)
        kek = derive_kek(secret, salt, dict(copy.kdf_params))
        return unwrap_dek(copy.wrapped_dek, kek)
    except EnvelopeError:
        raise
    except (ValueError, KeyError, TypeError) as exc:
        raise EnvelopeError("Stored key envelope is invalid") from exc


def create_client_envelope(
    dek: bytes,
    unlock_secret: str,
    recovery_secret: str,
    params: KdfParams | None = None,
) -> ClientEnvelope:
    """Wrap *dek* under both secrets and verify both copies."""
    envelope = ClientEnvelope(
        unlock=wrap_under_secret(dek, unlock_secret, params),
        recovery=wrap_under_secret(dek, recovery_secret, params),
    )
    _verify_envelope(envelope, dek, unlock_secret, recovery_secret)
    return envelope


def _verify_envelope(
    envelope: ClientEnvelope,
    dek: bytes,
    unlock_secret: str,
    recovery_secret: str,
) -> None:
    """Prove both copies unwrap to *dek* before anything persists."""
    if unwrap_with_secret(envelope.unlock, unlock_secret) != dek:
        raise EnvelopeError("Unlock copy failed verification")
    if unwrap_with_secret(envelope.recovery, recovery_secret) != dek:
        raise EnvelopeError("Recovery copy failed verification")


def setup_client_keys(
    unlock_secret: str,
    recovery_secret: str,
    params: KdfParams | None = None,
) -> tuple[bytes, ClientEnvelope]:
    """Create a fresh DEK on device and wrap it under both secrets."""
    dek = generate_dek()
    envelope = create_client_envelope(
        dek, unlock_secret, recovery_secret, params
    )
    return dek, envelope


def rewrap_unlock_copy(
    dek: bytes, new_unlock_secret: str, params: KdfParams | None = None
) -> WrappedDekCopy:
    """Re-wrap the same DEK under a new unlock secret (new salt)."""
    copy = wrap_under_secret(dek, new_unlock_secret, params)
    if unwrap_with_secret(copy, new_unlock_secret) != dek:
        raise EnvelopeError("Unlock copy failed verification")
    return copy


def unwrap_password_envelope(
    wrapped_dek: str,
    kdf_salt: str,
    kdf_params: KdfParams | None,
    password: str,
) -> bytes:
    """Open the pre-A3 login-password envelope (migration source)."""
    _require_secret(password, "Current password")
    params = dict(DEFAULT_KDF_PARAMS) if kdf_params is None else kdf_params
    try:
        kek = derive_kek(password, decode_salt(kdf_salt), params)
        return unwrap_dek(wrapped_dek, kek)
    except EnvelopeError:
        raise
    except (ValueError, KeyError, TypeError) as exc:
        raise EnvelopeError("Stored key envelope is invalid") from exc


def migrate_password_envelope(
    wrapped_dek: str, kdf_salt: str, kdf_params: KdfParams | None,
    current_password: str,
    unlock_secret: str,
    recovery_secret: str,
    params: KdfParams | None = None,
) -> tuple[bytes, ClientEnvelope]:
    """Move the existing DEK from the password wrap to A3 wraps.

    The DEK never changes, so ciphertext stays valid. A wrong
    current password raises and produces nothing.
    """
    dek = unwrap_password_envelope(
        wrapped_dek, kdf_salt, kdf_params, current_password
    )
    envelope = create_client_envelope(
        dek, unlock_secret, recovery_secret, params
    )
    return dek, envelope


def recover_dek(
    recovery_copy: WrappedDekCopy,
    recovery_secret: str,
    new_unlock_secret: str,
    params: KdfParams | None = None,
) -> tuple[bytes, WrappedDekCopy]:
    """Recover via the recovery copy; return a fresh unlock copy."""
    dek = unwrap_with_secret(recovery_copy, recovery_secret)
    return dek, rewrap_unlock_copy(dek, new_unlock_secret, params)


__all__ = [
    "ClientEnvelope",
    "KdfParams",
    "WrappedDekCopy",
    "create_client_envelope",
    "migrate_password_envelope",
    "recover_dek",
    "rewrap_unlock_copy",
    "setup_client_keys",
    "unwrap_password_envelope",
    "unwrap_with_secret",
    "wrap_under_secret",
]
