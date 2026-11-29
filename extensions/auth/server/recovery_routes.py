"""HTTP routes for account recovery-key management and use."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response, status

from extensions.auth.server.dependencies import require_auth
from extensions.auth.server.limiter import limiter
from extensions.auth.server.password_recovery_request import (
    PasswordRecoveryRequest,
)
from extensions.auth.server.recovery_key_password_request import (
    RecoveryKeyPasswordRequest,
)
from extensions.auth.server.recovery_service import (
    change_recovery_key,
    get_recovery_status,
    recover_password,
    revoke_recovery_key,
)

router = APIRouter()


@router.get("/recovery-key/status")
async def recovery_key_status(
    response: Response,
    account_id: int = Depends(require_auth),
) -> dict:
    """Return whether the signed-in account has a recovery key."""
    response.headers["Cache-Control"] = "no-store"
    return get_recovery_status(account_id)


@router.post("/recovery-key", status_code=status.HTTP_201_CREATED)
@limiter.limit("10/minute")
async def create_recovery_key(
    request: Request,
    response: Response,
    body: RecoveryKeyPasswordRequest,
    account_id: int = Depends(require_auth),
) -> dict:
    """Create a recovery secret after verifying the current password."""
    response.headers["Cache-Control"] = "no-store"
    return change_recovery_key(
        account_id, body.current_password.get_secret_value(), rotate=False
    )


@router.post("/recovery-key/rotate")
@limiter.limit("10/minute")
async def rotate_recovery_key(
    request: Request,
    response: Response,
    body: RecoveryKeyPasswordRequest,
    account_id: int = Depends(require_auth),
) -> dict:
    """Replace an existing recovery secret after password verification."""
    response.headers["Cache-Control"] = "no-store"
    return change_recovery_key(
        account_id, body.current_password.get_secret_value(), rotate=True
    )


@router.delete("/recovery-key")
@limiter.limit("10/minute")
async def delete_recovery_key(
    request: Request,
    response: Response,
    body: RecoveryKeyPasswordRequest,
    account_id: int = Depends(require_auth),
) -> dict:
    """Revoke the signed-in account's recovery secret."""
    response.headers["Cache-Control"] = "no-store"
    return revoke_recovery_key(
        account_id, body.current_password.get_secret_value()
    )


# nosemgrep: missing-auth-dependency (public reset verifies the recovery secret)
@router.post("/password-reset/recovery")
@limiter.limit("5/hour")
async def password_reset_with_recovery_key(
    request: Request,
    response: Response,
    body: PasswordRecoveryRequest,
) -> dict:
    """Recover the same encryption key and rotate all recovery credentials."""
    response.headers["Cache-Control"] = "no-store"
    return recover_password(
        body.email,
        body.recovery_key.get_secret_value(),
        body.new_password.get_secret_value(),
    )


__all__ = ["router"]
