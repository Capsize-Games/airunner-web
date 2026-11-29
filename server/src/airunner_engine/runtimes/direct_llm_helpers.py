"""Settings/content helpers for :class:`DirectLLMClient`.

Mirrors the settings application the cloud worker performs
(``CloudLLMWorker._configure_provider_settings`` /
``_apply_api_keys``): provider flags on a fresh
``LLMSettings``, with the persisted ``LLMGeneratorSettings``
``api_key``/``api_base_url`` row as the fallback store.
"""

from __future__ import annotations

import os
from typing import Any

from airunner_engine.contract_enums import ModelService

VENDOR_BASE = {
    ModelService.OPENROUTER.value: "https://openrouter.ai/api/v1",
    ModelService.OPENAI.value: "https://api.openai.com/v1",
    ModelService.OLLAMA.value: "http://localhost:11434",
}
KEY_ENV = {
    ModelService.OPENROUTER.value: "OPENROUTER_API_KEY",
    ModelService.OPENAI.value: "OPENAI_API_KEY",
}
_PROVIDERS = frozenset(VENDOR_BASE)


def known_provider(provider: str) -> bool:
    """Return whether *provider* is a direct-client backend."""
    return provider in _PROVIDERS


def service_key(provider: str) -> str:
    """Return the downloads-policy service key for *provider*."""
    from airunner_engine.downloads import policy

    keys = {
        ModelService.OPENROUTER.value: policy.SERVICE_OPENROUTER_KEY,
        ModelService.OPENAI.value: policy.SERVICE_OPENAI_KEY,
    }
    return keys[provider]


def env_key(provider: str) -> str:
    """Return the framework env key value for *provider*."""
    name = KEY_ENV.get(provider)
    return os.getenv(name, "") if name else ""


def db_setting_value(column: str) -> str:
    """Return one persisted generator-settings value, or ''."""
    try:
        from airunner_engine.database.models import (
            llm_generator_settings as db_mod,
        )

        row = db_mod.LLMGeneratorSettings.objects.first()
    except Exception:
        return ""
    value = getattr(row, column, None) if row else None
    return str(value) if value else ""


def _blank_settings() -> Any:
    """Return LLMSettings with every provider flag cleared."""
    from airunner_engine.llm.llm_settings import LLMSettings

    settings = LLMSettings()
    settings.use_local_llm = False
    settings.use_openrouter = False
    settings.use_ollama = False
    settings.use_openai = False
    settings.use_deepinfra = False
    settings.use_muse = False
    return settings


def build_llm_settings(
    provider: str, model: str, api_key: str, base_url: str
) -> Any:
    """Build the LLMSettings for one direct-backend request.

    Explicit key/base win; the persisted settings row fills
    gaps, exactly as the cloud worker applies it. The
    ``local-node`` key placeholder serves keyless user-run
    servers (ChatOpenAI refuses an empty key); it is not a
    secret and reaches only the endpoint the user typed.
    """
    settings = _blank_settings()
    key = api_key or db_setting_value("api_key")
    base = base_url or db_setting_value("api_base_url")
    if provider == ModelService.OPENROUTER.value:
        settings.use_openrouter = True
        settings.model = model
        settings.openrouter_api_key = key
        settings.api_base_url = base
    elif provider == ModelService.OLLAMA.value:
        settings.use_ollama = True
        settings.ollama_model = model
        if base:
            settings.ollama_base_url = base
    else:
        from airunner_engine.downloads.policy import (
            KEYLESS_PLACEHOLDER,
            is_keyless_llm_endpoint,
        )

        settings.use_openai = True
        settings.openai_model = model
        effective_base = base or VENDOR_BASE[provider]
        if not key and is_keyless_llm_endpoint(effective_base):
            key = KEYLESS_PLACEHOLDER
        settings.openai_api_key = key
        settings.api_base_url = base
    return settings


def langchain_messages(invocation: Any) -> list:
    """Convert contract messages to LangChain messages."""
    from langchain_core.messages import (
        AIMessage,
        HumanMessage,
        SystemMessage,
    )

    by_role = {
        "system": SystemMessage,
        "assistant": AIMessage,
        "user": HumanMessage,
    }
    return [
        by_role.get(m.role.value, HumanMessage)(content=m.content)
        for m in invocation.messages
        if m.content
    ]


def content_text(content: Any) -> str:
    """Return plain text from one LangChain message content."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                parts.append(str(part.get("text", "")))
            elif isinstance(part, str):
                parts.append(part)
        return "".join(parts)
    return "" if content is None else str(content)


def usage_metadata(result: Any) -> dict[str, int]:
    """Return token-usage metadata from one invoke result."""
    usage = getattr(result, "usage_metadata", None) or {}
    return {
        "prompt_tokens": int(usage.get("input_tokens", 0) or 0),
        "completion_tokens": int(usage.get("output_tokens", 0) or 0),
        "total_tokens": int(usage.get("total_tokens", 0) or 0),
    }


def failure_envelope(request_id: str) -> Any:
    """Build a typed failure envelope for one request."""
    from airunner_engine.ipc.messages import (
        EnvelopeStatus,
        ErrorEnvelope,
        ResponseEnvelope,
    )

    return ResponseEnvelope(
        request_id=request_id,
        status=EnvelopeStatus.FAILED,
        error=ErrorEnvelope(
            code="llm_backend_error",
            message="LLM backend request failed",
            retryable=True,
        ),
    )


__all__ = [
    "VENDOR_BASE",
    "build_llm_settings",
    "content_text",
    "db_setting_value",
    "env_key",
    "failure_envelope",
    "known_provider",
    "langchain_messages",
    "service_key",
    "usage_metadata",
]
