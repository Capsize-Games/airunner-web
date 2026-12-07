"""Validation helpers for Local Node AI model settings routes."""

from __future__ import annotations

from urllib.parse import urlparse

from fastapi import HTTPException

from projects.uwuchat.local_node.airunner_probe import (
    CODE_AUTH_REQUIRED,
    DEFAULT_AIRUNNER_BASE_URL,
    airunner_v1_base,
    verify_airunner_endpoint,
)
from projects.uwuchat.local_node.model_probe import (
    ProbeError,
    list_ollama_models,
)
from projects.uwuchat.local_node.model_settings import (
    DEFAULT_OLLAMA_BASE_URL,
    PROVIDER_AIRUNNER,
    PROVIDER_OLLAMA,
    PROVIDER_OPENROUTER,
    ModelSettings,
)


def fail(code: str, message: str) -> HTTPException:
    """Build one typed plain-words failure."""
    return HTTPException(
        status_code=400, detail={"code": code, "message": message}
    )


def bad_address() -> HTTPException:
    """Return the shared unreadable-address failure."""
    return fail(
        "bad_address",
        "That address does not look right. Check it and try again.",
    )


def check_address(base_url: str, api_key: str) -> str:
    """Return the trimmed address when the local gate allows it."""
    from airunner_engine.downloads.endpoint_gate import llm_endpoint_allowed

    value = base_url.strip()
    if urlparse(value).scheme not in ("http", "https"):
        raise bad_address()
    if not llm_endpoint_allowed(value, api_key):
        raise fail(
            "address_needs_key",
            "That address is on the internet, so it needs your "
            "key. Add your key, or use an address on this "
            "computer or your home network.",
        )
    return value


def local_probe_base(base_url: str, default_url: str) -> str:
    """Return the probe address when it stays local/LAN."""
    from airunner_engine.downloads.endpoint_gate import (
        is_keyless_llm_endpoint,
    )

    base = base_url.strip() or default_url
    if urlparse(base).scheme not in ("http", "https"):
        raise bad_address()
    if not is_keyless_llm_endpoint(base):
        raise fail(
            "address_not_local",
            "Use an address on this computer or your home "
            "network for the on-this-computer choice.",
        )
    return base


def _ollama_models_or_fail(base_url: str) -> list[str]:
    """Return models at *base_url*, or fail in plain words."""
    try:
        models = list_ollama_models(base_url)
    except ProbeError:
        raise fail(
            "ollama_unreachable",
            "Could not reach Ollama at that address. "
            "Make sure Ollama is open, then try again.",
        ) from None
    if not models:
        raise fail(
            "ollama_no_models",
            "Ollama is there, but it has no models yet. "
            "Add one in Ollama first, then try again.",
        )
    return models


def _verify_ollama(settings: ModelSettings) -> ModelSettings:
    """Check Ollama answers before the choice is saved."""
    from airunner_engine.downloads.endpoint_gate import (
        is_keyless_llm_endpoint,
    )

    if not is_keyless_llm_endpoint(settings.base_url):
        return settings
    models = _ollama_models_or_fail(settings.base_url)
    if settings.model and settings.model not in models:
        raise fail(
            "ollama_model_missing",
            "Ollama does not have that model yet. "
            "Pick one it has, then try again.",
        )
    if settings.model:
        return settings
    return ModelSettings(
        provider=settings.provider,
        model=models[0],
        base_url=settings.base_url,
        api_key=settings.api_key,
    )


def _verify_airunner(settings: ModelSettings) -> ModelSettings:
    """Check the local AI Runner engine answers before saving."""
    base = airunner_v1_base(settings.base_url or DEFAULT_AIRUNNER_BASE_URL)
    checked = check_address(base, settings.api_key)
    try:
        model = verify_airunner_endpoint(
            checked, settings.model, api_key=settings.api_key
        )
    except ProbeError as exc:
        if exc.code == CODE_AUTH_REQUIRED:
            raise fail(
                "airunner_auth",
                "AI Runner asked for a token. Paste its loopback token "
                "or API key, then try again.",
            ) from None
        raise fail(
            "airunner_unreachable",
            "Could not reach AI Runner at that address. Start "
            "Capsize-Games/airunner, then try again.",
        ) from None
    return ModelSettings(
        provider=settings.provider,
        model=model,
        base_url=checked,
        api_key=settings.api_key,
    )


def _validate_openrouter(settings: ModelSettings) -> None:
    """Check the online choice has a key and a safe address."""
    if not settings.api_key:
        raise fail(
            "key_missing",
            "Add your OpenRouter key to use the online choice.",
        )
    if settings.base_url:
        check_address(settings.base_url, settings.api_key)


def validate_model_choice(settings: ModelSettings) -> ModelSettings:
    """Check one merged choice against the local gate rules."""
    if settings.provider == PROVIDER_AIRUNNER:
        return _verify_airunner(settings)
    if settings.provider == PROVIDER_OLLAMA:
        base = settings.base_url or DEFAULT_OLLAMA_BASE_URL
        checked = check_address(base, settings.api_key)
        ready = ModelSettings(
            provider=settings.provider,
            model=settings.model,
            base_url=checked,
            api_key=settings.api_key,
        )
        return _verify_ollama(ready)
    if settings.provider == PROVIDER_OPENROUTER:
        _validate_openrouter(settings)
    return settings
