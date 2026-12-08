"""Local Node pairing and sync routes (local app only)."""

from __future__ import annotations

import json
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from extensions.auth.server.dependencies import require_auth
from projects.uwuchat.local_node.config import LocalNodeConfig
from projects.uwuchat.local_node.pairing_store import (
    complete_pairing,
    create_pairing_code,
    list_devices,
    load_sync_payload,
    revoke_device,
    save_sync_payload,
    verify_device_token,
)

router = APIRouter()


class PairCompleteIn(BaseModel):
    """One-time pairing code redemption payload."""

    code: str
    label: str = "Browser"


def _require_local_node(request: Request) -> LocalNodeConfig:
    """Return the node config, or 404 when not the local app."""
    from airunner_engine.conf.env_flags import is_offline_mode

    config = getattr(request.app.state, "local_node_config", None)
    if config is None or not is_offline_mode():
        raise HTTPException(status_code=404, detail="Not found")
    return config


NodeConfigDep = Annotated[
    LocalNodeConfig, Depends(_require_local_node)
]


def _require_device(
    config: NodeConfigDep,
    token: str = Header(default="", alias="X-UwUChat-Device-Token"),
) -> dict[str, object]:
    """Authenticate a paired browser device via X-UwUChat-Device-Token."""
    device = verify_device_token(config.data_dir, token)
    if device is None:
        raise HTTPException(
            status_code=401, detail="Invalid or revoked device token"
        )
    return device


@router.post("/pair/start")
async def pair_start(
    config: NodeConfigDep,
    account_id: int = Depends(require_auth),
) -> dict[str, str]:
    """Mint a short-lived one-time pairing code for the local owner."""
    return create_pairing_code(config.data_dir)


# nosemgrep: missing-auth-dependency (one-time pairing code auth)
@router.post("/pair/complete")
async def pair_complete(
    body: PairCompleteIn,
    config: NodeConfigDep,
) -> dict[str, str]:
    """Exchange a valid one-time pairing code for a device token."""
    issued = complete_pairing(config.data_dir, body.code, body.label)
    if issued is None:
        raise HTTPException(
            status_code=401, detail="Invalid or expired pairing code"
        )
    return issued


@router.get("/devices")
async def get_devices(
    config: NodeConfigDep,
    account_id: int = Depends(require_auth),
) -> dict[str, object]:
    """List paired devices for the local owner."""
    return {"devices": list_devices(config.data_dir)}


@router.delete("/devices/{device_id}")
async def delete_device(
    device_id: str,
    config: NodeConfigDep,
    account_id: int = Depends(require_auth),
) -> dict[str, object]:
    """Revoke a paired device, immediately invalidating its token."""
    if not revoke_device(config.data_dir, device_id):
        raise HTTPException(status_code=404, detail="Device not found")
    return {"revoked": True, "device_id": device_id}


def _extract_payload(raw_bytes: bytes) -> str:
    """Extract sync payload string from JSON wrapper or raw body."""
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Empty sync payload")
    text = raw_bytes.decode("utf-8")
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail="Invalid JSON") from exc
    if isinstance(parsed, dict) and isinstance(parsed.get("payload"), str):
        return parsed["payload"]
    return text


@router.post("/push")
async def push_sync(
    request: Request,
    config: NodeConfigDep,
    _device: dict[str, object] = Depends(_require_device),
) -> dict[str, object]:
    """Store an encrypted or merged sync bundle from a paired device."""
    payload = _extract_payload(await request.body())
    try:
        updated_at = save_sync_payload(config.data_dir, payload)
    except ValueError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    return {"ok": True, "updated_at": updated_at}


@router.get("/pull")
async def pull_sync(
    config: NodeConfigDep,
    _device: dict[str, object] = Depends(_require_device),
) -> dict[str, str | None]:
    """Return the latest stored sync payload to a paired device."""
    return load_sync_payload(config.data_dir)


async def _dispatch_pair_complete(
    request: Request, config: LocalNodeConfig
) -> JSONResponse:
    """Handle /pair/complete bypassing JWT middleware cleanly."""
    try:
        raw = json.loads((await request.body()).decode("utf-8"))
        body = PairCompleteIn.model_validate(raw)
    except Exception:
        return JSONResponse(
            status_code=400, content={"detail": "Invalid body"}
        )
    issued = complete_pairing(config.data_dir, body.code, body.label)
    if issued is None:
        return JSONResponse(
            status_code=401,
            content={"detail": "Invalid or expired pairing code"},
        )
    return JSONResponse(status_code=200, content=issued)


async def _dispatch_push(
    request: Request, config: LocalNodeConfig
) -> JSONResponse:
    """Store sync payload after device token verification."""
    try:
        payload = _extract_payload(await request.body())
        updated_at = save_sync_payload(config.data_dir, payload)
    except HTTPException as exc:
        return JSONResponse(
            status_code=exc.status_code, content={"detail": exc.detail}
        )
    except ValueError as exc:
        return JSONResponse(status_code=413, content={"detail": str(exc)})
    return JSONResponse(
        status_code=200, content={"ok": True, "updated_at": updated_at}
    )


async def _dispatch_device_sync(
    request: Request, config: LocalNodeConfig, method: str
) -> JSONResponse:
    """Handle /push and /pull authenticated by device token."""
    token = request.headers.get("X-UwUChat-Device-Token", "")
    if verify_device_token(config.data_dir, token) is None:
        return JSONResponse(
            status_code=401,
            content={"detail": "Invalid or revoked device token"},
        )
    if method == "GET":
        return JSONResponse(
            status_code=200, content=load_sync_payload(config.data_dir)
        )
    return await _dispatch_push(request, config)


async def dispatch_device_auth_sync(request: Request) -> JSONResponse | None:
    """Serve pairing-code and device-token sync endpoints on Local Node."""
    path, method = request.url.path, request.method.upper()
    targets = {
        ("POST", "/api/v1/uwuchat/sync/pair/complete"),
        ("POST", "/api/v1/uwuchat/sync/push"),
        ("GET", "/api/v1/uwuchat/sync/pull"),
    }
    if (method, path) not in targets:
        return None
    try:
        config = _require_local_node(request)
    except HTTPException as exc:
        return JSONResponse(
            status_code=exc.status_code, content={"detail": exc.detail}
        )
    if path.endswith("/pair/complete"):
        return await _dispatch_pair_complete(request, config)
    return await _dispatch_device_sync(request, config, method)


__all__ = ["dispatch_device_auth_sync", "router"]
