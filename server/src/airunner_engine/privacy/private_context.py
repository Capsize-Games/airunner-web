"""Default-deny policy for personal data entering hosted model context."""

from __future__ import annotations

import os

_LOCAL_VALUES = frozenset({"local", "ollama"})


def _truthy(name: str) -> bool:
    return os.environ.get(name, "").strip().lower() in {
        "1", "true", "yes", "on",
    }


def private_inference_provider() -> str:
    """Return the configured private-context mode."""
    return os.environ.get(
        "CAPSIZE_KNOWLEDGE_PRIVATE_INFERENCE", "disabled"
    ).strip().lower() or "disabled"


def private_inference_enabled() -> bool:
    """Return whether private records may enter a local model context."""
    if private_inference_provider() not in _LOCAL_VALUES:
        return False
    provider = os.environ.get("AIRUNNER_LLM_PROVIDER", "").strip().lower()
    return not provider or provider in _LOCAL_VALUES


def hosted_memory_fallback_enabled() -> bool:
    """Return whether background memory may explicitly use hosted inference.

    This is a separate opt-in from private local inference. It is refused when
    the configured provider is local, preventing a local deployment from
    silently falling back to a hosted service.
    """
    provider = os.environ.get("AIRUNNER_LLM_PROVIDER", "").strip().lower()
    if provider in _LOCAL_VALUES:
        return False
    return _truthy("CAPSIZE_KNOWLEDGE_ALLOW_HOSTED_MEMORY")


def memory_model_access_enabled() -> bool:
    """Return whether a background memory model may receive conversation text."""
    return private_inference_enabled() or hosted_memory_fallback_enabled()


__all__ = [
    "hosted_memory_fallback_enabled",
    "memory_model_access_enabled",
    "private_inference_enabled",
    "private_inference_provider",
]
