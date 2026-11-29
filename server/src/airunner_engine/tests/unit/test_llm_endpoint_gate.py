"""Offline-gate semantics for user-configured LLM endpoints.

Gate off (hosted): endpoint checks never block and the
per-service consent decides exactly as before. Gate on
(Local Node): loopback and LAN endpoints pass, a public
endpoint passes only with the user's own key, and
everything else stays blocked at the builder layer.
"""

from __future__ import annotations

import pytest

from airunner_engine.conf import settings
from airunner_engine.downloads import policy

_GATE_ENVS = (
    "AIRUNNER_OFFLINE_MODE",
    "OPENROUTER_API_KEY",
    "OPENAI_API_KEY",
)


@pytest.fixture()
def gate(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Start hosted with consent defaulting; tests opt in."""
    for name in _GATE_ENVS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(
        policy,
        "get_bool_setting",
        lambda name, default: default,
    )
    settings.invalidate()
    yield monkeypatch
    settings.invalidate()


def _offline(gate: pytest.MonkeyPatch) -> None:
    gate.setenv("AIRUNNER_OFFLINE_MODE", "1")


@pytest.mark.parametrize(
    "base_url",
    [
        "http://127.0.0.1:11434/v1",
        "http://localhost:8080/v1",
        "http://[::1]:8080/v1",
        "http://192.168.1.20:11434/v1",
        "http://10.0.0.5:8080/v1",
    ],
)
def test_offline_loopback_and_lan_allowed(
    gate: pytest.MonkeyPatch, base_url: str
) -> None:
    """Gate on: loopback/LAN endpoints pass without a key."""
    _offline(gate)
    assert policy.llm_endpoint_allowed(base_url) is True


@pytest.mark.parametrize(
    "base_url",
    [
        "https://openrouter.ai/api/v1",
        "https://api.example.com/v1",
        "http://8.8.8.8:8080/v1",
    ],
)
def test_offline_public_needs_user_key(
    gate: pytest.MonkeyPatch, base_url: str
) -> None:
    """Gate on: public endpoints need the user's own key."""
    _offline(gate)
    assert policy.llm_endpoint_allowed(base_url) is False
    assert policy.llm_endpoint_allowed(base_url, "  ") is False
    assert policy.llm_endpoint_allowed(base_url, "sk-x") is True


@pytest.mark.parametrize("base_url", ["", None, "not-a-url"])
def test_offline_unusable_endpoint_blocked(
    gate: pytest.MonkeyPatch, base_url: str | None
) -> None:
    """Gate on: an endpoint with no usable host is blocked."""
    _offline(gate)
    assert policy.llm_endpoint_allowed(base_url, "sk-x") is False


def test_offline_placeholder_is_not_a_user_key(
    gate: pytest.MonkeyPatch,
) -> None:
    """Gate on: the keyless placeholder never opens public."""
    _offline(gate)
    assert policy.llm_endpoint_allowed(
        "https://openrouter.ai/api/v1", "local-node"
    ) is False
    assert policy.llm_endpoint_allowed(
        "https://openrouter.ai/api/v1", " local-node "
    ) is False


@pytest.mark.parametrize(
    "base_url",
    [
        "http://169.254.169.254/latest",
        "http://[fe80::1]:8080/v1",
        "http://224.0.0.1:8080/v1",
        "http://0.0.0.0:8080/v1",
    ],
)
def test_offline_link_local_and_special_blocked(
    gate: pytest.MonkeyPatch, base_url: str
) -> None:
    """Gate on: link-local/multicast/unspecified never pass."""
    _offline(gate)
    assert policy.llm_endpoint_allowed(base_url, "sk-x") is False


def test_gate_off_endpoint_never_blocks(
    gate: pytest.MonkeyPatch,
) -> None:
    """Gate off: endpoint allowed; consent still decides."""
    assert policy.llm_endpoint_allowed(
        "https://openrouter.ai/api/v1"
    ) is True
    assert policy.llm_service_allowed(
        policy.SERVICE_OPENROUTER_KEY,
        "https://openrouter.ai/api/v1",
    ) is True


def test_gate_off_consent_still_decides(
    gate: pytest.MonkeyPatch,
) -> None:
    """Gate off + consent off: the LLM service check denies."""
    gate.setattr(
        policy, "get_bool_setting", lambda name, default: False
    )
    assert policy.llm_service_allowed(
        policy.SERVICE_OPENROUTER_KEY,
        "https://openrouter.ai/api/v1",
        "sk-x",
    ) is False


def test_offline_service_carveout_is_endpoint_scoped(
    gate: pytest.MonkeyPatch,
) -> None:
    """Gate on: only the configured endpoint+key passes."""
    _offline(gate)
    assert policy.is_service_allowed(
        policy.SERVICE_OPENROUTER_KEY
    ) is False
    assert policy.llm_service_allowed(
        policy.SERVICE_OPENROUTER_KEY,
        "https://openrouter.ai/api/v1",
        "sk-user",
    ) is True
    assert policy.llm_service_allowed(
        policy.SERVICE_OPENROUTER_KEY,
        "https://openrouter.ai/api/v1",
    ) is False
    assert policy.is_service_allowed(
        policy.SERVICE_HUGGINGFACE_KEY
    ) is False


def test_openrouter_builder_gate(
    gate: pytest.MonkeyPatch,
) -> None:
    """Builder: offline+no key raises; user key constructs."""
    from airunner_engine.cloud.llm.model_builders import (
        create_openrouter_model,
    )

    _offline(gate)
    with pytest.raises(ValueError, match="disabled"):
        create_openrouter_model("", "vendor/model-x")
    model = create_openrouter_model(
        "sk-user-fake",
        "vendor/model-x",
        base_url="http://127.0.0.1:9/v1",
    )
    assert str(model.openai_api_base) == "http://127.0.0.1:9/v1"


def test_openai_builder_base_url_and_gate(
    gate: pytest.MonkeyPatch,
) -> None:
    """Builder: loopback-stub base passes; key is plumbed."""
    from airunner_engine.cloud.llm.model_builders import (
        create_openai_model,
    )

    _offline(gate)
    model = create_openai_model(
        "local-node",
        "model-x",
        base_url="http://127.0.0.1:9/v1",
    )
    assert str(model.openai_api_base) == "http://127.0.0.1:9/v1"
    assert model.openai_api_key.get_secret_value() == "local-node"


def test_hosted_openrouter_builder_unchanged(
    gate: pytest.MonkeyPatch,
) -> None:
    """Gate off: default OpenRouter endpoint, no base given."""
    from airunner_engine.cloud.llm.model_builders import (
        create_openrouter_model,
    )

    model = create_openrouter_model("sk-hosted", "vendor/model-x")
    assert str(model.openai_api_base) == (
        "https://openrouter.ai/api/v1"
    )
