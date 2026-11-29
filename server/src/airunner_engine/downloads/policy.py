"""Service-owned access policy helpers for external services."""

from __future__ import annotations

from typing import Mapping

from airunner_engine.config.local_settings_store import get_bool_setting
from airunner_engine.config.local_settings_store import set_setting
from airunner_engine.config.local_settings_store import set_settings
from airunner_engine.downloads.endpoint_gate import (
    KEYLESS_PLACEHOLDER,
    is_keyless_llm_endpoint,
    llm_endpoint_allowed,
)

PRIVACY_CONSENT_SHOWN_KEY = "privacy/consent_shown"
SERVICE_HUGGINGFACE_KEY = "privacy/allow_huggingface"
SERVICE_CIVITAI_KEY = "privacy/allow_civitai"
SERVICE_DUCKDUCKGO_KEY = "privacy/allow_duckduckgo"
SERVICE_OPENMETEO_KEY = "privacy/allow_openmeteo"
SERVICE_OPENROUTER_KEY = "privacy/allow_openrouter"
SERVICE_OPENAI_KEY = "privacy/allow_openai"
SERVICE_DEEPINFRA_KEY = "privacy/allow_deepinfra"
SERVICE_MUSE_KEY = "privacy/allow_muse"

SERVICE_POLICY_KEYS = (
    SERVICE_HUGGINGFACE_KEY,
    SERVICE_CIVITAI_KEY,
    SERVICE_DUCKDUCKGO_KEY,
    SERVICE_OPENMETEO_KEY,
    SERVICE_OPENROUTER_KEY,
    SERVICE_OPENAI_KEY,
    SERVICE_DEEPINFRA_KEY,
    SERVICE_MUSE_KEY,
)

_SERVICE_DEFAULTS = {
    SERVICE_CIVITAI_KEY: True,
    SERVICE_DUCKDUCKGO_KEY: True,
    SERVICE_HUGGINGFACE_KEY: True,
    SERVICE_OPENAI_KEY: True,
    SERVICE_OPENMETEO_KEY: True,
    SERVICE_OPENROUTER_KEY: True,
    SERVICE_DEEPINFRA_KEY: True,
    SERVICE_MUSE_KEY: True,
}


def service_default(key: str) -> bool:
    """Return the default consent value for one external service."""
    return _SERVICE_DEFAULTS.get(key, True)


def privacy_consent_shown() -> bool:
    """Return whether the privacy consent screen has been acknowledged."""
    return get_bool_setting(PRIVACY_CONSENT_SHOWN_KEY, False)


def is_service_allowed(key: str) -> bool:
    """Return whether one external service is allowed by policy.

    While the offline master gate is engaged no external service
    is allowed, whatever the per-service consent value says
    (EGRESS F-3/F-5/F-10); with the gate unset the persisted
    per-service value decides exactly as before.
    """
    from airunner_engine.conf.env_flags import is_offline_mode

    if is_offline_mode():
        return False
    return get_bool_setting(key, service_default(key))


def llm_service_allowed(
    key: str, base_url: str | None, api_key: str | None = None
) -> bool:
    """Return whether service *key* may serve one LLM call.

    The per-service consent decides exactly as before; while
    the offline gate is engaged (where consent reads false
    for every service), a user-configured endpoint that
    satisfies :func:`llm_endpoint_allowed` is the user's own
    consent for that endpoint only — never a blanket allow.
    """
    if is_service_allowed(key):
        return True
    from airunner_engine.conf.env_flags import is_offline_mode

    return is_offline_mode() and llm_endpoint_allowed(
        base_url, api_key
    )


def set_privacy_consent_shown(shown: bool = True) -> None:
    """Persist whether the privacy consent dialog has been acknowledged."""
    set_setting(PRIVACY_CONSENT_SHOWN_KEY, shown)


def set_service_allowed(key: str, allowed: bool) -> None:
    """Persist one external service policy setting."""
    set_setting(key, allowed)


def set_service_settings(
    values: Mapping[str, bool],
    *,
    consent_shown: bool | None = None,
) -> None:
    """Persist multiple service policy settings in one write."""
    payload = {key: bool(value) for key, value in values.items()}
    if consent_shown is not None:
        payload[PRIVACY_CONSENT_SHOWN_KEY] = consent_shown
    set_settings(payload)


def is_huggingface_allowed() -> bool:
    """Return whether HuggingFace downloads are allowed."""
    return is_service_allowed(SERVICE_HUGGINGFACE_KEY)


def is_civitai_allowed() -> bool:
    """Return whether CivitAI downloads are allowed."""
    return is_service_allowed(SERVICE_CIVITAI_KEY)


def is_duckduckgo_allowed() -> bool:
    """Return whether DuckDuckGo search is allowed."""
    return is_service_allowed(SERVICE_DUCKDUCKGO_KEY)


def is_openmeteo_allowed() -> bool:
    """Return whether Open-Meteo weather access is allowed."""
    return is_service_allowed(SERVICE_OPENMETEO_KEY)


def is_openrouter_allowed() -> bool:
    """Return whether OpenRouter access is allowed."""
    return is_service_allowed(SERVICE_OPENROUTER_KEY)


def is_openai_allowed() -> bool:
    """Return whether OpenAI access is allowed."""
    return is_service_allowed(SERVICE_OPENAI_KEY)


def is_deepinfra_allowed() -> bool:
    """Return whether DeepInfra access is allowed."""
    return is_service_allowed(SERVICE_DEEPINFRA_KEY)


def is_muse_allowed() -> bool:
    """Return whether Meta Muse access is allowed."""
    return is_service_allowed(SERVICE_MUSE_KEY)


__all__ = [
    "PRIVACY_CONSENT_SHOWN_KEY",
    "SERVICE_CIVITAI_KEY",
    "SERVICE_DUCKDUCKGO_KEY",
    "SERVICE_HUGGINGFACE_KEY",
    "SERVICE_OPENAI_KEY",
    "SERVICE_OPENMETEO_KEY",
    "SERVICE_OPENROUTER_KEY",
    "SERVICE_POLICY_KEYS",
    "is_civitai_allowed",
    "is_deepinfra_allowed",
    "is_duckduckgo_allowed",
    "is_huggingface_allowed",
    "is_openai_allowed",
    "is_muse_allowed",
    "is_openmeteo_allowed",
    "is_openrouter_allowed",
    "SERVICE_DEEPINFRA_KEY",
    "SERVICE_MUSE_KEY",
    "is_service_allowed",
    "KEYLESS_PLACEHOLDER",
    "is_keyless_llm_endpoint",
    "llm_endpoint_allowed",
    "llm_service_allowed",
    "privacy_consent_shown",
    "service_default",
    "set_privacy_consent_shown",
    "set_service_allowed",
    "set_service_settings",
]
