"""A3 client-keys and encryption-unlock API routes.

Mounted on Local Node boots (without requiring ``uwuchat_hosted``) and
included in ``uwuchat_hosted``'s capsize-identity router for hosted mode.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response

from extensions.auth.server.dependencies import require_auth
from extensions.auth.server.limiter import limiter
from projects.uwuchat_hosted.server.capsize_identity import (
    client_keys_request as _ck_req,
)
from projects.uwuchat_hosted.server.capsize_identity import (
    client_keys_service as _ck_svc,
)
from projects.uwuchat_hosted.server.capsize_identity.password_request import (
    CurrentPasswordRequest,
)
from projects.uwuchat_hosted.server.capsize_identity.unlock_service import (
    unlock_encryption,
)

ClientKeysMigrateRequest = _ck_req.ClientKeysMigrateRequest
ClientKeysRecoverRequest = _ck_req.ClientKeysRecoverRequest
ClientKeysRewrapRequest = _ck_req.ClientKeysRewrapRequest
client_keys_status = _ck_svc.client_keys_status
migrate_client_keys = _ck_svc.migrate_client_keys
recover_client_keys = _ck_svc.recover_client_keys
rewrap_client_keys = _ck_svc.rewrap_client_keys

router = APIRouter()


@router.post("/unlock")
@limiter.limit("10/minute")
async def capsize_identity_unlock(
    request: Request,
    response: Response,
    body: CurrentPasswordRequest,
    account_id: int = Depends(require_auth),
) -> dict:
    """Unlock encrypted chat via A3 unlock secret or account password."""
    response.headers["Cache-Control"] = "no-store"
    return unlock_encryption(
        account_id, body.current_password.get_secret_value()
    )


@router.get("/client-keys/status")
async def capsize_client_keys_status(
    response: Response,
    account_id: int = Depends(require_auth),
) -> dict:
    """Report A3 migration state (Local Node only)."""
    response.headers["Cache-Control"] = "no-store"
    return client_keys_status(account_id)


@router.post("/client-keys/migrate")
@limiter.limit("5/minute")
async def capsize_client_keys_migrate(
    request: Request,
    response: Response,
    body: ClientKeysMigrateRequest,
    account_id: int = Depends(require_auth),
) -> dict:
    """Migrate the password wrap to client-held wraps (§7)."""
    response.headers["Cache-Control"] = "no-store"
    return migrate_client_keys(
        account_id,
        body.current_password.get_secret_value(),
        body.unlock_secret.get_secret_value(),
        body.recovery_secret.get_secret_value(),
    )


@router.post("/client-keys/rewrap")
@limiter.limit("5/minute")
async def capsize_client_keys_rewrap(
    request: Request,
    response: Response,
    body: ClientKeysRewrapRequest,
    account_id: int = Depends(require_auth),
) -> dict:
    """Re-wrap the same DEK under fresh client secrets."""
    response.headers["Cache-Control"] = "no-store"
    return rewrap_client_keys(
        account_id,
        body.current_unlock_secret.get_secret_value(),
        body.unlock_secret.get_secret_value(),
        body.recovery_secret.get_secret_value(),
    )


@router.post("/client-keys/recover")
@limiter.limit("5/minute")
async def capsize_client_keys_recover(
    request: Request,
    response: Response,
    body: ClientKeysRecoverRequest,
    account_id: int = Depends(require_auth),
) -> dict:
    """Recover via the recovery secret; set a new unlock secret."""
    response.headers["Cache-Control"] = "no-store"
    return recover_client_keys(
        account_id,
        body.recovery_secret.get_secret_value(),
        body.unlock_secret.get_secret_value(),
    )


__all__ = ["router"]
