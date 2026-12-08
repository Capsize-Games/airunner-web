"""Generic password-based DEK unlock route for locked sessions."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, SecretStr

from airunner_engine.conf.env_flags import is_offline_mode
from airunner_engine.utils.crypto.dek_cache import cache_set
from airunner_engine.utils.crypto.user_envelope import (
    DEFAULT_KDF_PARAMS,
    EnvelopeError,
    decode_salt,
    derive_kek,
    unwrap_dek,
)
from extensions.auth.server.dependencies import require_auth
from extensions.auth.server.jwt import (
    create_access_token,
    create_refresh_token,
)
from extensions.auth.server.limiter import limiter
from extensions.auth.server.models import Account
from extensions.auth.server.passwords import verify_password
from extensions.auth.server.storage import public_session

router = APIRouter()


class UnlockRequest(BaseModel):
    """Password payload for unlocking a locked session's DEK."""

    current_password: SecretStr


def _uses_client_keys(session: Any, account_id: int) -> bool:
    """Return whether *account_id* uses A3 client-key unlock."""
    if not is_offline_mode():
        return False
    try:
        from projects.uwuchat.server.models.client_key_envelope import (
            ClientKeyEnvelope,
        )
    except ImportError:
        return False
    row = (
        session.query(ClientKeyEnvelope.id)
        .filter_by(account_id=account_id)
        .first()
    )
    return row is not None


def _is_account_unavailable(account: Account | None) -> bool:
    """Return True when the account cannot be unlocked."""
    return (
        not account
        or not account.is_active
        or account.deleted
        or account.is_suspended
        or account.is_banned
    )


def _load_active_account(session: Any, account_id: int) -> Account:
    """Load and validate an active, non-client-key account."""
    account = (
        session.query(Account)
        .filter_by(id=account_id)
        .with_for_update()
        .first()
    )
    if _is_account_unavailable(account):
        raise HTTPException(404, "Account not found")
    if _uses_client_keys(session, account_id):
        raise HTTPException(
            409,
            "Account uses client-key unlock; "
            "use /api/v1/auth/capsize/unlock",
        )
    return account


def _unwrap_account_dek(account: Account, password: str) -> bytes:
    """Verify *password* and unwrap the account's password-derived DEK."""
    if not account.password_hash or not verify_password(
        password, account.password_hash
    ):
        raise HTTPException(400, "Current password is incorrect")
    if not account.wrapped_dek or not account.dek_kdf_salt:
        raise HTTPException(409, "Encryption key envelope is unavailable")
    try:
        salt = decode_salt(account.dek_kdf_salt)
        params = account.dek_kdf_params or dict(DEFAULT_KDF_PARAMS)
        kek = derive_kek(password, salt, params)
        return unwrap_dek(account.wrapped_dek, kek)
    except (EnvelopeError, ValueError, KeyError, TypeError):
        raise HTTPException(400, "Current password is incorrect") from None


def _unlocked_payload(account: Account) -> dict[str, Any]:
    """Build an unlocked token response for the verified account."""
    version = int(account.token_version or 0)
    return {
        "unlocked": True,
        "access_token": create_access_token(
            account.id, account.tenant_schema, version, dek_unlocked=True
        ),
        "refresh_token": create_refresh_token(
            account.id, version, dek_unlocked=True
        ),
        "token_type": "bearer",
        "tenant_key": account.tenant_schema,
    }


def unlock_with_password(account_id: int, password: str) -> dict[str, Any]:
    """Verify password, unwrap DEK into cache, and return unlocked data."""
    with public_session() as session:
        account = _load_active_account(session, account_id)
        dek = _unwrap_account_dek(account, password)
        payload = _unlocked_payload(account)
    cache_set(account_id, dek)
    return payload


@router.post("/unlock")
@limiter.limit("10/minute")
async def auth_unlock(
    request: Request,
    response: Response,
    body: UnlockRequest,
    account_id: int = Depends(require_auth),
) -> dict[str, Any]:
    """Unlock a stale encryption session with the account password."""
    response.headers["Cache-Control"] = "no-store"
    return unlock_with_password(
        account_id, body.current_password.get_secret_value()
    )


__all__ = ["router", "unlock_with_password"]
