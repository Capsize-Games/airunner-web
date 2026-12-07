"""WS-RPC mirror of the Local Node AI model settings.

The shipped client reaches the app over the unified events
socket (``request()``), not HTTP, so the same three paths
are registered here as well. All rules (local gate, saved
key never sent back, address checks) are shared with
``model_routes``. This module is imported by ``boot`` only,
so a hosted app never registers these handlers.
"""

from __future__ import annotations

from typing import Any

from airunner_engine.api.routes.events_rpc import _rpc_register
from fastapi import HTTPException
from pydantic import ValidationError

from projects.uwuchat.local_node.airunner_probe import (
    DEFAULT_AIRUNNER_BASE_URL,
    airunner_v1_base,
    discover_loopback_token,
    list_airunner_models,
)
from projects.uwuchat.local_node.config import LocalNodeConfig
from projects.uwuchat.local_node.llm_backend import (
    apply_model_settings,
    env_managed,
)
from projects.uwuchat.local_node.model_probe import (
    ProbeError,
    list_ollama_models,
)
from projects.uwuchat.local_node.model_routes import (
    ModelChoiceIn,
    ProbeIn,
    _merge,
)
from projects.uwuchat.local_node.model_settings import (
    DEFAULT_OLLAMA_BASE_URL,
    ModelSettings,
    load_settings,
    public_view,
    save_settings,
)
from projects.uwuchat.local_node.model_validation import (
    local_probe_base,
    validate_model_choice,
)

_BASE = "/api/v1/uwuchat/local-model"


def _gate(kw: dict[str, Any]) -> LocalNodeConfig | None:
    """Return the node config when this is the local app."""
    from airunner_engine.conf.env_flags import is_offline_mode

    state = getattr(getattr(kw.get("ws"), "app", None), "state", None)
    config = getattr(state, "local_node_config", None)
    if config is None or not is_offline_mode():
        return None
    return config


def _auth(kw: dict[str, Any]) -> int | None:
    """Return the signed-in account id for this socket."""
    from airunner_engine.api.ws_tenant import resolve_ws_tenant

    ws = kw.get("ws")
    if ws is None:
        return None
    _tenant, account_id = resolve_ws_tenant(ws)
    return account_id


def _err(status: int, code: str, message: str) -> dict[str, Any]:
    """Return one typed plain-words RPC failure."""
    return {"status": status, "body": {"error": message, "code": code}}


def _guard(
    kw: dict[str, Any],
) -> tuple[LocalNodeConfig | None, dict[str, Any] | None]:
    """Return the node config, or a gate/sign-in failure."""
    config = _gate(kw)
    if config is None:
        return None, _err(404, "not_local", "Not found")
    if _auth(kw) is None:
        return None, _err(401, "sign_in", "Sign in first.")
    return config, None


@_rpc_register("GET", _BASE)
async def _rpc_get(body: dict, **kw: Any) -> dict[str, Any]:
    """Return the saved choice, without the saved key."""
    config, failed = _guard(kw)
    if failed is not None or config is None:
        return failed or _err(404, "not_local", "Not found")
    saved = load_settings(config.data_dir)
    view = public_view(saved, env_managed=env_managed())
    return {"status": 200, "body": view}


def _http_err(exc: HTTPException) -> dict[str, Any]:
    """Turn one shared HTTP failure into an RPC failure."""
    detail = exc.detail
    if isinstance(detail, dict):
        return _err(
            exc.status_code,
            str(detail.get("code", "bad_choice")),
            str(detail.get("message", "Could not save that choice.")),
        )
    return _err(exc.status_code, "bad_choice", str(detail))


def _parse_choice(
    body: dict, config: LocalNodeConfig
) -> ModelSettings | dict[str, Any]:
    """Return the checked choice, or an RPC failure dict."""
    try:
        return validate_model_choice(
            _merge(
                ModelChoiceIn.model_validate(body or {}),
                load_settings(config.data_dir),
            )
        )
    except ValidationError:
        return _err(400, "bad_choice", "That choice is not complete.")
    except HTTPException as exc:
        return _http_err(exc)


@_rpc_register("PUT", _BASE)
async def _rpc_put(body: dict, **kw: Any) -> dict[str, Any]:
    """Save one AI model choice and start using it now."""
    config, failed = _guard(kw)
    if failed is not None or config is None:
        return failed or _err(404, "not_local", "Not found")
    choice = _parse_choice(body, config)
    if isinstance(choice, dict):
        return choice
    save_settings(config.data_dir, choice)
    if not env_managed():
        apply_model_settings(kw["ws"].app, choice)
    view = public_view(choice, env_managed=env_managed())
    return {"status": 200, "body": view}


@_rpc_register("POST", f"{_BASE}/probe-ollama")
async def _rpc_probe(body: dict, **kw: Any) -> dict[str, Any]:
    """Check one local Ollama address and list its models."""
    _config, failed = _guard(kw)
    if failed is not None:
        return failed
    try:
        req = ProbeIn.model_validate(body or {})
        base = local_probe_base(req.base_url, DEFAULT_OLLAMA_BASE_URL)
    except HTTPException as exc:
        return _http_err(exc)
    try:
        models = list_ollama_models(base)
    except ProbeError as exc:
        result = {"ok": False, "code": exc.code, "models": []}
        return {"status": 200, "body": result}
    result = {"ok": True, "code": "", "models": models}
    return {"status": 200, "body": result}


@_rpc_register("POST", f"{_BASE}/probe-airunner")
async def _rpc_probe_airunner(body: dict, **kw: Any) -> dict[str, Any]:
    """Check one local Capsize-Games/airunner engine and list its models."""
    _config, failed = _guard(kw)
    if failed is not None:
        return failed
    try:
        req = ProbeIn.model_validate(body or {})
        base = airunner_v1_base(
            local_probe_base(req.base_url, DEFAULT_AIRUNNER_BASE_URL)
        )
    except HTTPException as exc:
        return _http_err(exc)
    has_tok = bool(discover_loopback_token())
    try:
        models = list_airunner_models(base, api_key=req.api_key)
    except ProbeError as exc:
        res = {
            "ok": False, "code": exc.code, "models": [],
            "has_loopback_token": has_tok,
        }
        return {"status": 200, "body": res}
    res = {
        "ok": True, "code": "", "models": models,
        "has_loopback_token": has_tok,
    }
    return {"status": 200, "body": res}


__all__: list[str] = []
