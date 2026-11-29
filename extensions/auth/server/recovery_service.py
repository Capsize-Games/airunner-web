"""Account recovery-key operations preserving the existing user DEK."""

from __future__ import annotations

import datetime

from airunner_engine.utils.crypto.dek_cache import cache_set
from airunner_engine.utils.crypto.user_envelope import (
    DEFAULT_KDF_PARAMS,
    EnvelopeError,
    decode_salt,
    derive_kek,
    encode_salt,
    generate_kdf_salt,
    unwrap_dek,
    wrap_dek,
)
from fastapi import HTTPException
from sqlalchemy import func

from extensions.auth.server.jwt import (
    create_access_token,
    create_refresh_token,
)
from extensions.auth.server.models import Account
from extensions.auth.server.password_policy import (
    validate_password_strength,
)
from extensions.auth.server.password_reset_token import PasswordResetToken
from extensions.auth.server.passwords import (
    dummy_verify,
    hash_password,
    verify_password,
)
from extensions.auth.server.recovery_key_crypto import (
    create_recovery_envelope,
    unwrap_dek_for_recovery,
)
from extensions.auth.server.storage import public_session


def get_recovery_status(account_id: int) -> dict:
    """Return recovery-key status without exposing any secret material."""
    with public_session() as session:
        account = session.get(Account, account_id)
        return _status_payload(account)


def _status_payload(account: Account | None) -> dict:
    """Build the public status response for an account."""
    created = account.recovery_key_created_at if account else None
    return {
        "enabled": bool(account and account.recovery_wrapped_dek),
        "created_at": created.isoformat() if created else None,
    }


def _locked_account(session, account_id: int) -> Account:
    """Load an account row under a write lock."""
    account = (
        session.query(Account)
        .filter(Account.id == account_id)
        .with_for_update()
        .first()
    )
    if (
        account is None
        or not account.is_active
        or account.deleted
        or account.is_suspended
        or account.is_banned
    ):
        raise HTTPException(400, "Account is unavailable")
    return account


def _verify_current_password(account: Account, password: str) -> None:
    """Require a local password before changing recovery credentials."""
    if not account.password_hash or not verify_password(
        password, account.password_hash
    ):
        raise HTTPException(400, "Current password is incorrect")


def _unwrap_password_dek(account: Account, password: str) -> bytes:
    """Unwrap the account DEK using its current password envelope."""
    if not account.wrapped_dek or not account.dek_kdf_salt:
        raise HTTPException(409, "Encryption key envelope is unavailable")
    try:
        salt = decode_salt(account.dek_kdf_salt)
        params = account.dek_kdf_params or dict(DEFAULT_KDF_PARAMS)
        return unwrap_dek(
            account.wrapped_dek, derive_kek(password, salt, params)
        )
    except (EnvelopeError, ValueError, KeyError, TypeError):
        raise HTTPException(400, "Current password is incorrect") from None


def change_recovery_key(
    account_id: int, password: str, *, rotate: bool
) -> dict:
    """Create or rotate an owner-controlled recovery wrapper."""
    with public_session() as session:
        account = _locked_account(session, account_id)
        _verify_current_password(account, password)
        _check_key_state(account, rotate)
        dek = _unwrap_password_dek(account, password)
        result = _store_new_recovery_wrapper(account, dek)
        cache_set(account_id, dek)
    return result


def _check_key_state(account: Account, rotate: bool) -> None:
    """Reject duplicate create and rotation without an existing key."""
    exists = bool(account.recovery_wrapped_dek)
    if exists == (not rotate):
        detail = "Recovery key already exists" if exists else "No recovery key"
        raise HTTPException(409, detail)


def _store_new_recovery_wrapper(account: Account, dek: bytes) -> dict:
    """Persist only the encrypted DEK and return the new secret once."""
    key, wrapped = create_recovery_envelope(dek)
    created = datetime.datetime.now(datetime.timezone.utc)
    account.recovery_wrapped_dek = wrapped
    account.recovery_key_created_at = created
    return {"recovery_key": key, "created_at": created.isoformat()}


def revoke_recovery_key(account_id: int, password: str) -> dict:
    """Remove the recovery wrapper after verifying the account password."""
    with public_session() as session:
        account = _locked_account(session, account_id)
        _verify_current_password(account, password)
        account.recovery_wrapped_dek = None
        account.recovery_key_created_at = None
    return {"enabled": False}


def recover_password(email: str, recovery_key: str, new_password: str) -> dict:
    """Restore the same DEK, change password, and rotate recovery secret."""
    _validate_new_password(new_password)
    with public_session() as session:
        account = _account_for_recovery(session, email)
        dek = _valid_recovery_dek(account, recovery_key)
        replacement = _persist_recovery(account, dek, new_password)
        _invalidate_reset_tokens(session, int(account.id))
        cache_set(int(account.id), dek)
        token_data = _issue_recovery_tokens(account)
    return {**token_data, "recovery_key": replacement}


def _validate_new_password(password: str) -> None:
    """Apply the shared password-strength policy before lookup."""
    result = validate_password_strength(password)
    if not result.is_valid:
        raise HTTPException(400, result.reason)


def _account_for_recovery(session, email: str) -> Account | None:
    """Find and lock a candidate account without revealing existence."""
    normalized = email.strip().lower()
    return (
        session.query(Account)
        .filter(func.lower(Account.email) == normalized)
        .with_for_update()
        .first()
    )


def _valid_recovery_dek(account: Account | None, key: str) -> bytes:
    """Unwrap the account DEK or return the same generic recovery error."""
    if (
        account is None
        or not account.is_active
        or account.deleted
        or account.is_suspended
        or account.is_banned
    ):
        dummy_verify()
        raise HTTPException(400, "Invalid recovery details")
    wrapper = account.recovery_wrapped_dek
    if not wrapper:
        dummy_verify()
        raise HTTPException(400, "Invalid recovery details")
    try:
        return unwrap_dek_for_recovery(wrapper, key)
    except (EnvelopeError, ValueError, TypeError):
        dummy_verify()
        raise HTTPException(400, "Invalid recovery details") from None


def _persist_recovery(
    account: Account, dek: bytes, password: str
) -> str:
    """Rewrap the unchanged DEK under fresh password and recovery keys."""
    salt = generate_kdf_salt()
    account.wrapped_dek = wrap_dek(dek, derive_kek(password, salt))
    account.dek_kdf_salt = encode_salt(salt)
    account.dek_kdf_params = dict(DEFAULT_KDF_PARAMS)
    account.dek_version = (account.dek_version or 1) + 1
    account.password_hash = hash_password(password)
    account.token_version = (account.token_version or 0) + 1
    return _store_new_recovery_wrapper(account, dek)["recovery_key"]


def _invalidate_reset_tokens(session, account_id: int) -> None:
    """Prevent older email-reset links overriding successful recovery."""
    session.query(PasswordResetToken).filter(
        PasswordResetToken.account_id == account_id,
        PasswordResetToken.used.is_(False),
    ).update({"used": True}, synchronize_session=False)


def _issue_recovery_tokens(account: Account) -> dict:
    """Issue a fresh token pair after the version bump commits."""
    version = int(account.token_version or 0)
    return {
        "access_token": create_access_token(
            int(account.id), account.tenant_schema, version
        ),
        "refresh_token": create_refresh_token(int(account.id), version),
        "token_type": "bearer",
        "tenant_key": account.tenant_schema,
    }


__all__ = [
    "change_recovery_key",
    "get_recovery_status",
    "recover_password",
    "revoke_recovery_key",
]
