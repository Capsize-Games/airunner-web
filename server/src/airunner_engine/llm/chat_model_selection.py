"""Account-scoped chat model listing and selection.

The model picker offers every model in the synced OpenRouter
catalog. The account's pick persists on its tenant
LLMGeneratorSettings row (api_model/model_service); chat requests
without an explicit model resolve to the saved pick, else no
override (static pipeline defaults rule).
"""

from __future__ import annotations

import re
from typing import Any

from airunner_engine.conf.model_settings import (
    MUSE_SPARK_CONTRIBUTOR_MODEL,
)

DEFAULT_CHAT_MODEL = MUSE_SPARK_CONTRIBUTOR_MODEL
_MODEL_SERVICE = "openrouter"
_MAX_MODEL_ID = 200
_CATALOG_ID_RE = re.compile(r"[^/\s]+/[^/\s]+")
_LOCAL_MODEL_SUFFIXES = (".gguf", ".safetensors", ".bin", ".pt", ".onnx")


def list_chat_models() -> dict[str, Any]:
    """Return catalog models plus the account's selection."""
    from airunner_engine.llm.openrouter_catalog import (
        list_models,
        sync_catalog,
    )

    models = list_models()
    if not models:
        sync_catalog()
        models = list_models()
    return {
        "models": [_serialize(row) for row in models],
        "selected": selected_chat_model(),
        "default": DEFAULT_CHAT_MODEL,
    }


def _serialize(row: Any) -> dict[str, Any]:
    """Return the dropdown fields for one cached catalog row."""
    model_id = str(getattr(row, "model_id", ""))
    return {
        "model_id": model_id,
        "display_name": str(
            getattr(row, "display_name", "") or model_id
        ),
    }


def selected_chat_model() -> str | None:
    """Return the account's saved OpenRouter pick, if any."""
    from airunner_engine.database.models.llm_generator_settings import (
        LLMGeneratorSettings,
    )

    try:
        row = LLMGeneratorSettings.objects.first()
    except Exception:
        return None
    if row is None:
        return None
    if getattr(row, "model_service", None) != _MODEL_SERVICE:
        return None
    value = getattr(row, "api_model", None)
    return str(value) if value else None


def select_chat_model(model_id: str) -> str | None:
    """Persist the account's pick after catalog validation.

    A blank id clears the saved pick; later requests fall back
    to static routing.
    """
    cleaned = _clean(model_id)
    if not cleaned:
        _clear_selection()
        return None
    _require_known(cleaned, sync_first=True)
    from airunner_engine.database.models.llm_generator_settings import (
        LLMGeneratorSettings,
    )

    row = LLMGeneratorSettings.objects.first()
    if row is None:
        LLMGeneratorSettings.objects.create(
            api_model=cleaned, model_service=_MODEL_SERVICE
        )
    else:
        LLMGeneratorSettings.objects.update(
            row.id, api_model=cleaned, model_service=_MODEL_SERVICE
        )
    return cleaned


def resolve_chat_model(explicit: str | None) -> str | None:
    """Return the model id one chat request should use, if any.

    Legacy local model paths pass through when no account pick exists.
    A saved account pick takes precedence over those older per-request
    paths so it applies consistently across web, desktop, and MCP.
    """
    if explicit is not None and str(explicit).strip():
        cleaned = _clean(explicit)
        if not _looks_like_catalog_id(cleaned):
            return selected_chat_model()
        _require_known(cleaned, sync_first=False)
        return cleaned
    return selected_chat_model()


def _looks_like_catalog_id(model_id: str) -> bool:
    """Return True when *model_id* has vendor/name shape.

    Filesystem paths (absolute, dotted, suffixed, backslashed)
    are legacy local selections and skip catalog validation.
    """
    lowered = model_id.lower()
    if (
        model_id.startswith((".", "/", "~"))
        or "\\" in model_id
        or lowered.endswith(_LOCAL_MODEL_SUFFIXES)
    ):
        return False
    return _CATALOG_ID_RE.fullmatch(model_id) is not None


def _clear_selection() -> None:
    """Drop the saved pick without touching other settings."""
    from airunner_engine.database.models.llm_generator_settings import (
        LLMGeneratorSettings,
    )

    row = LLMGeneratorSettings.objects.first()
    if row is None:
        return
    LLMGeneratorSettings.objects.update(row.id, api_model="")


def _clean(model_id: str) -> str:
    """Strip and bound a client-supplied model id."""
    return str(model_id).strip()[:_MAX_MODEL_ID]


def _require_known(model_id: str, sync_first: bool) -> None:
    """Raise ValueError when *model_id* is verifiably unknown."""
    if _catalog_has(model_id):
        return
    if sync_first:
        from airunner_engine.llm.openrouter_catalog import sync_catalog

        sync_catalog()
        if _catalog_has(model_id):
            return
        raise ValueError(_unknown_message(model_id))
    if _catalog_empty():
        # Unverifiable on the hot path — let the provider decide;
        # its errors surface specifically to the client.
        return
    raise ValueError(_unknown_message(model_id))


def _catalog_has(model_id: str) -> bool:
    """Return True when the cache holds *model_id*."""
    from airunner_engine.database.models.openrouter_model import (
        OpenRouterModel,
    )

    try:
        found = (
            OpenRouterModel.objects.query()
            .filter(OpenRouterModel.model_id == model_id)
            .first()
        )
    except Exception:
        return True
    return found is not None


def _catalog_empty() -> bool:
    """Return True when the cache holds no models at all."""
    from airunner_engine.database.models.openrouter_model import (
        OpenRouterModel,
    )

    try:
        rows = OpenRouterModel.objects.query().limit(1).all()
    except Exception:
        return True
    return not rows


def _unknown_message(model_id: str) -> str:
    """Return the client-safe unknown-model message."""
    return f"Unknown model '{model_id}'. Pick one from the model list."


__all__ = [
    "DEFAULT_CHAT_MODEL",
    "list_chat_models",
    "resolve_chat_model",
    "select_chat_model",
    "selected_chat_model",
]
