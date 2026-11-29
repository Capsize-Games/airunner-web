"""RPC handlers: privacy settings."""

from __future__ import annotations

import logging
from typing import Any

from airunner_engine.api.routes.events import (
    _rpc_error_response,
    _rpc_register,
)
from airunner_engine.api.ws_tenant import resolve_ws_tenant

logger = logging.getLogger(__name__)


def _privacy_auth(kw: dict) -> int | None:
    """Resolve and return the account_id from the WS context.

    Returns None when the socket is unauthenticated — callers must
    reject the request with a 401-equivalent response.
    """
    ws = kw.get("ws")
    if ws is None:
        return None
    _tenant, account_id = resolve_ws_tenant(ws)
    return account_id


_POLICY_PREFIX = "privacy/allow_"


def _service_names() -> tuple[str, ...]:
    """Return client-facing service names from the policy keys."""
    from airunner_engine.downloads.policy import SERVICE_POLICY_KEYS

    return tuple(
        key[len(_POLICY_PREFIX):]
        for key in SERVICE_POLICY_KEYS
        if key.startswith(_POLICY_PREFIX)
    )


def _services_body() -> dict[str, bool]:
    """Return the current consent state for every service.

    Backed by the persisted policy store (``downloads.policy``)
    — the same layer egress checks consult — so the settings
    UI reports what the fetch paths will actually honour.
    """
    from airunner_engine.downloads.policy import is_service_allowed

    return {
        name: is_service_allowed(f"{_POLICY_PREFIX}{name}")
        for name in _service_names()
    }


@_rpc_register("GET", "/api/v1/settings/privacy")
async def _rpc_privacy_get(body: dict, **kwargs: Any) -> dict[str, Any]:
    """Return privacy settings."""
    account_id = _privacy_auth(kwargs)
    if account_id is None:
        return {"status": 401, "body": {"error": "Authentication required"}}
    try:
        return {"status": 200, "body": {"services": _services_body()}}
    except (OSError, ValueError) as exc:
        return _rpc_error_response(
            exc,
            logger=logger,
            context="privacy read failed",
        )


@_rpc_register("PUT", "/api/v1/settings/privacy")
async def _rpc_privacy_update(body: dict, **kwargs: Any) -> dict[str, Any]:
    """Update privacy settings."""
    account_id = _privacy_auth(kwargs)
    if account_id is None:
        return {"status": 401, "body": {"error": "Authentication required"}}
    services: dict = body.get("services", {})
    try:
        from airunner_engine.downloads.policy import (
            set_service_settings,
        )

        known = set(_service_names())
        updates = {
            f"{_POLICY_PREFIX}{name}": bool(enabled)
            for name, enabled in services.items()
            if name in known
        }
        set_service_settings(updates)
        return {"status": 200, "body": {"services": _services_body()}}
    except (OSError, ValueError) as exc:
        return _rpc_error_response(
            exc,
            logger=logger,
            context="privacy update failed",
        )
