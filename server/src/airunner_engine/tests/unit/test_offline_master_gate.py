"""Offline master gate (PKG S3 / P8) over every egress flag.

With ``AIRUNNER_OFFLINE_MODE`` unset the framework keeps its
hosted defaults byte-for-byte; with the gate on, every catalogued
egress flag is forced off regardless of its individual env or
overlay value, and one real call-site per flag family proves no
network attempt is made (EGRESS_INVENTORY F-1…F-10).
"""

from __future__ import annotations

import os

import pytest

from airunner_engine.conf import settings
from airunner_engine.conf.env_flags import OFFLINE_GATED_FLAGS
from airunner_engine.conf.env_flags import flag_enabled
from airunner_engine.conf.env_flags import is_offline_mode
from airunner_engine.downloads.policy import SERVICE_POLICY_KEYS
from airunner_engine.downloads.policy import is_service_allowed

_ALL_ENVS = (
    "AIRUNNER_OFFLINE_MODE",
    "AIRUNNER_CATALOG_SYNC_ENABLED",
    "AIRUNNER_PRICING_FETCH_ENABLED",
    "AIRUNNER_GEOIP_ENABLED",
    "AIRUNNER_SKIP_CATALOG_SYNC",
    "AIRUNNER_PROJECT",
    "HF_HUB_OFFLINE",
    "TRANSFORMERS_OFFLINE",
)


class _FakeResponse:
    """Minimal stand-in for a ``requests`` catalog response."""

    def raise_for_status(self) -> None:
        """Accept every status (the fake never fails)."""

    def json(self) -> dict:
        """Return an empty catalog payload."""
        return {"data": []}


@pytest.fixture()
def clean_gate(monkeypatch: pytest.MonkeyPatch):
    """Clear gate/flag env vars and the cached settings store."""
    for name in _ALL_ENVS:
        monkeypatch.delenv(name, raising=False)
    settings.invalidate()
    yield monkeypatch
    settings.invalidate()


@pytest.fixture()
def http_calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record every ``requests.get`` URL instead of doing HTTP."""
    calls: list[str] = []

    def _fake_get(url: str, timeout: int = 0) -> _FakeResponse:
        calls.append(url)
        return _FakeResponse()

    monkeypatch.setattr("requests.get", _fake_get)
    return calls


def test_gate_unset_is_online(clean_gate) -> None:
    """No gate env and no overlay: the engine stays online."""
    assert not is_offline_mode()


def test_gate_explicit_zero_is_online(clean_gate) -> None:
    """An explicit 0 keeps hosted behaviour, like services."""
    clean_gate.setenv("AIRUNNER_OFFLINE_MODE", "0")
    assert not is_offline_mode()


@pytest.mark.parametrize("name", sorted(OFFLINE_GATED_FLAGS))
def test_gate_off_preserves_flag_defaults(
    clean_gate, name: str
) -> None:
    """Gate unset: each egress flag keeps its framework default."""
    assert flag_enabled(name, True)


@pytest.mark.parametrize("name", sorted(OFFLINE_GATED_FLAGS))
def test_gate_on_forces_flag_off(clean_gate, name: str) -> None:
    """Gate on + flag explicitly on: the gate still wins."""
    clean_gate.setenv("AIRUNNER_OFFLINE_MODE", "1")
    clean_gate.setenv(name, "1")
    assert is_offline_mode()
    assert not flag_enabled(name, True)


def test_gate_on_exports_hf_offline_envs(clean_gate) -> None:
    """Gate on sets the HF library offline envs (F-4)."""
    clean_gate.setenv("AIRUNNER_OFFLINE_MODE", "1")
    assert is_offline_mode()
    assert os.environ.get("HF_HUB_OFFLINE") == "1"
    assert os.environ.get("TRANSFORMERS_OFFLINE") == "1"


@pytest.mark.parametrize("key", SERVICE_POLICY_KEYS)
def test_gate_on_denies_every_service(clean_gate, key: str) -> None:
    """Gate on denies every per-service consent key (F-10)."""
    clean_gate.setenv("AIRUNNER_OFFLINE_MODE", "1")
    assert not is_service_allowed(key)


@pytest.mark.parametrize("key", SERVICE_POLICY_KEYS)
def test_gate_off_keeps_service_defaults(
    clean_gate, key: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Gate unset: the stored/default value decides unchanged."""
    from airunner_engine.downloads import policy

    monkeypatch.setattr(
        policy,
        "get_bool_setting",
        lambda name, default: default,
    )
    assert is_service_allowed(key)


def test_catalog_no_request_when_gate_on(
    clean_gate, http_calls: list[str]
) -> None:
    """Gate on beats an explicit catalog-sync opt-in (F-1)."""
    from airunner_engine.llm.openrouter_catalog import sync_catalog

    clean_gate.setenv("AIRUNNER_OFFLINE_MODE", "1")
    clean_gate.setenv("AIRUNNER_CATALOG_SYNC_ENABLED", "1")
    assert sync_catalog() == 0
    assert http_calls == []


def test_pricing_no_request_when_gate_on(
    clean_gate, http_calls: list[str], monkeypatch
) -> None:
    """Gate on keeps pricing cache-only despite opt-in (F-1)."""
    from airunner_engine.llm import pricing

    monkeypatch.setattr(pricing, "_query_cache", lambda mid: None)
    pricing._fetch_failed.clear()
    pricing._fetch_in_flight.clear()
    clean_gate.setenv("AIRUNNER_OFFLINE_MODE", "1")
    clean_gate.setenv("AIRUNNER_PRICING_FETCH_ENABLED", "1")
    try:
        assert pricing.lookup_pricing("vendor/model-gated") == {}
    finally:
        pricing._fetch_failed.clear()
    assert http_calls == []


def test_safe_fetch_blocked_offline_typed(clean_gate) -> None:
    """Gate on: safe_fetch raises the offline type, pre-DNS."""
    from airunner_engine.url_safety import OfflineModeBlocked
    from airunner_engine.url_safety import SSRFBlocked
    from airunner_engine.url_safety import safe_fetch_url

    clean_gate.setenv("AIRUNNER_OFFLINE_MODE", "1")
    with pytest.raises(OfflineModeBlocked):
        safe_fetch_url("https://example.com/page")
    assert issubclass(OfflineModeBlocked, SSRFBlocked)


def test_cloud_builder_denied_when_gate_on(clean_gate) -> None:
    """Gate on: the OpenRouter builder fails before any socket."""
    from airunner_engine.cloud.llm.model_builders import (
        _raise_if_remote_disabled,
    )
    from airunner_engine.downloads.policy import (
        is_openrouter_allowed,
    )

    clean_gate.setenv("AIRUNNER_OFFLINE_MODE", "1")
    assert not is_openrouter_allowed()
    with pytest.raises(ValueError, match="disabled"):
        _raise_if_remote_disabled(
            "OpenRouter", is_openrouter_allowed()
        )
