"""Local Node AI model settings routes (local app only).

Mounted by ``boot`` on the Local Node app only — a hosted app never gets
these paths. Every route re-checks the local gate and requires a signed-in
account. Saved API keys are never echoed back to the browser.
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from extensions.auth.server.dependencies import require_auth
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

router = APIRouter()


class ModelChoiceIn(BaseModel):
    """One AI model choice sent from the settings screen."""

    provider: Literal["airunner", "ollama", "openrouter", "none"]
    model: str = ""
    base_url: str = ""
    api_key: str | None = None


class ProbeIn(BaseModel):
    """One local model address to check from the settings screen."""

    base_url: str = ""
    api_key: str = ""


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


def _merge(body: ModelChoiceIn, saved: ModelSettings) -> ModelSettings:
    """Merge one incoming choice over saved without cross-provider key leak."""
    typed = (body.api_key or "").strip()
    if typed:
        key = typed
    elif body.provider == saved.provider:
        key = saved.api_key
    else:
        key = ""
    return ModelSettings(
        provider=body.provider,
        model=body.model.strip(),
        base_url=body.base_url.strip(),
        api_key=key.strip(),
    )


@router.get("")
async def get_model_choice(
    config: NodeConfigDep,
    account_id: int = Depends(require_auth),
) -> dict[str, object]:
    """Return the saved choice, without the saved key."""
    saved = load_settings(config.data_dir)
    return public_view(saved, env_managed=env_managed())


@router.put("")
async def put_model_choice(
    body: ModelChoiceIn,
    request: Request,
    config: NodeConfigDep,
    account_id: int = Depends(require_auth),
) -> dict[str, object]:
    """Save one AI model choice and start using it now."""
    saved = load_settings(config.data_dir)
    choice = validate_model_choice(_merge(body, saved))
    save_settings(config.data_dir, choice)
    if not env_managed():
        apply_model_settings(request.app, choice)
    return public_view(choice, env_managed=env_managed())


@router.post("/probe-ollama")
async def probe_ollama(
    body: ProbeIn,
    config: NodeConfigDep,
    account_id: int = Depends(require_auth),
) -> dict[str, object]:
    """Check one local Ollama address and list its models."""
    base = local_probe_base(body.base_url, DEFAULT_OLLAMA_BASE_URL)
    try:
        models = list_ollama_models(base)
    except ProbeError as exc:
        return {"ok": False, "code": exc.code, "models": []}
    return {"ok": True, "code": "", "models": models}


@router.post("/probe-airunner")
async def probe_airunner(
    body: ProbeIn,
    config: NodeConfigDep,
    account_id: int = Depends(require_auth),
) -> dict[str, object]:
    """Check one local Capsize-Games/airunner engine and list its models."""
    base = airunner_v1_base(
        local_probe_base(body.base_url, DEFAULT_AIRUNNER_BASE_URL)
    )
    try:
        models = list_airunner_models(base, api_key=body.api_key)
    except ProbeError as exc:
        return {
            "ok": False,
            "code": exc.code,
            "models": [],
            "has_loopback_token": bool(discover_loopback_token()),
        }
    return {
        "ok": True,
        "code": "",
        "models": models,
        "has_loopback_token": bool(discover_loopback_token()),
    }


__all__ = ["router"]
