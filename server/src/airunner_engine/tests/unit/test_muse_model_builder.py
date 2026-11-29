"""Meta Muse provider builder wiring (OpenAI-compatible endpoint)."""

from __future__ import annotations

from typing import Any

import pytest


def _allow_muse(monkeypatch: pytest.MonkeyPatch, allowed: bool) -> None:
    import airunner_engine.downloads.policy as policy

    monkeypatch.setattr(policy, "is_muse_allowed", lambda: allowed)


def test_create_muse_model_targets_meta_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The builder passes key/model to ChatOpenAI at api.meta.ai."""
    import airunner_engine.cloud.llm.model_builders as builders

    seen: dict[str, Any] = {}

    class Recorder:
        def __init__(self, **kwargs: Any) -> None:
            seen.update(kwargs)

    _allow_muse(monkeypatch, True)
    monkeypatch.setattr(builders, "_require_chat_openai", lambda: Recorder)
    builders.create_muse_model(api_key="k", model_name="m")
    assert seen["model"] == "m"
    assert seen["openai_api_key"] == "k"
    assert seen["openai_api_base"] == "https://api.meta.ai/v1"


def test_create_muse_model_refused_when_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A disabled Muse service raises before touching the API."""
    from airunner_engine.cloud.llm.model_builders import (
        create_muse_model,
    )

    _allow_muse(monkeypatch, False)
    with pytest.raises(ValueError, match="Muse is disabled"):
        create_muse_model(api_key="k")


def test_muse_dispatch_uses_meta_key() -> None:
    """The muse runtime requires META_API_KEY and forwards it."""
    from airunner_engine.cloud.llm.provider_creation import (
        create_provider_model_from_runtime,
    )
    from airunner_engine.llm.runtime_config import ProviderRuntimeConfig

    seen: dict[str, Any] = {}

    def _boom(**kwargs: Any) -> Any:
        raise AssertionError("wrong provider builder called")

    def _muse(**kwargs: Any) -> Any:
        seen.update(kwargs)
        return "muse-model"

    config = ProviderRuntimeConfig(provider="muse", api_key="k")
    model = create_provider_model_from_runtime(
        provider_runtime=config,
        create_openrouter_model=_boom,
        create_ollama_model=_boom,
        create_openai_model=_boom,
        create_muse_model=_muse,
    )
    assert model == "muse-model"
    assert seen["api_key"] == "k"

    with pytest.raises(ValueError, match="META_API_KEY"):
        create_provider_model_from_runtime(
            provider_runtime=ProviderRuntimeConfig(provider="muse"),
            create_openrouter_model=_boom,
            create_ollama_model=_boom,
            create_openai_model=_boom,
            create_muse_model=_muse,
        )
