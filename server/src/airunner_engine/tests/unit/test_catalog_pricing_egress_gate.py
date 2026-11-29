"""Offline-first gates for OpenRouter catalog/pricing fetches.

Framework defaults keep both fetches on; a product conf overlay
may ship them off (product-side tests cover that overlay), and
an explicit env var wins over the overlay. When off,
``sync_catalog`` and both pricing fetch paths must make no
HTTP request at all — cost/catalog reads stay cache-only.
"""

from __future__ import annotations

import pytest

from airunner_engine.conf import settings
from airunner_engine.conf.env_flags import flag_enabled

_FLAG_ENVS = (
    "AIRUNNER_CATALOG_SYNC_ENABLED",
    "AIRUNNER_PRICING_FETCH_ENABLED",
    "AIRUNNER_SKIP_CATALOG_SYNC",
    "AIRUNNER_PROJECT",
)


class _FakeResponse:
    """Minimal stand-in for a ``requests`` catalog response."""

    def raise_for_status(self) -> None:
        """Accept every status (the fake never fails)."""

    def json(self) -> dict:
        """Return an empty catalog payload."""
        return {"data": []}


@pytest.fixture()
def clean_flags(monkeypatch: pytest.MonkeyPatch):
    """Clear flag env vars and the cached settings store."""
    for name in _FLAG_ENVS:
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


def test_framework_defaults_keep_fetches_on(clean_flags) -> None:
    """No project overlay: catalog and pricing fetches stay on."""
    assert flag_enabled("AIRUNNER_CATALOG_SYNC_ENABLED", True)
    assert flag_enabled("AIRUNNER_PRICING_FETCH_ENABLED", True)


def test_legacy_skip_forces_catalog_off(clean_flags) -> None:
    """The pre-existing SKIP env stays a hard-off for catalog."""
    from airunner_engine.llm.openrouter_catalog import (
        catalog_sync_enabled,
    )

    clean_flags.setenv("AIRUNNER_CATALOG_SYNC_ENABLED", "1")
    clean_flags.setenv("AIRUNNER_SKIP_CATALOG_SYNC", "1")
    assert not catalog_sync_enabled()


def test_sync_catalog_no_request_when_off(
    clean_flags, http_calls: list[str]
) -> None:
    """Disabled catalog sync returns 0 without any HTTP call."""
    from airunner_engine.llm.openrouter_catalog import sync_catalog

    clean_flags.setenv("AIRUNNER_CATALOG_SYNC_ENABLED", "0")
    assert sync_catalog() == 0
    assert http_calls == []


def test_sync_catalog_fetches_when_on(
    clean_flags, http_calls: list[str]
) -> None:
    """Explicitly enabled catalog sync performs the fetch."""
    from airunner_engine.llm.openrouter_catalog import sync_catalog

    clean_flags.setenv("AIRUNNER_CATALOG_SYNC_ENABLED", "1")
    assert sync_catalog() == 0  # empty fake catalog
    assert len(http_calls) == 1


def _pricing_module(monkeypatch: pytest.MonkeyPatch):
    """Return ``llm.pricing`` with cache-miss guards neutralised."""
    from airunner_engine.llm import pricing

    monkeypatch.setattr(pricing, "_query_cache", lambda mid: None)
    pricing._fetch_failed.clear()
    pricing._fetch_in_flight.clear()
    return pricing


def test_pricing_lookup_no_request_when_off(
    clean_flags, http_calls: list[str], monkeypatch
) -> None:
    """Disabled pricing fetch answers unknown, with no HTTP call."""
    pricing = _pricing_module(monkeypatch)
    clean_flags.setenv("AIRUNNER_PRICING_FETCH_ENABLED", "0")
    try:
        assert pricing.lookup_pricing("vendor/model-off") == {}
    finally:
        pricing._fetch_failed.clear()
    assert http_calls == []


def test_pricing_lookup_fetches_when_on(
    clean_flags, http_calls: list[str], monkeypatch
) -> None:
    """Explicitly enabled pricing fetch hits the catalog URL."""
    pricing = _pricing_module(monkeypatch)
    clean_flags.setenv("AIRUNNER_PRICING_FETCH_ENABLED", "1")
    try:
        assert pricing.lookup_pricing("vendor/model-on") == {}
    finally:
        pricing._fetch_failed.clear()
    assert len(http_calls) == 1


def _fetch_module(monkeypatch: pytest.MonkeyPatch):
    """Return token-usage ``_pricing_fetch`` with cache misses."""
    from airunner_engine.api.routes.token_usage_routes import (
        _pricing_fetch,
    )

    monkeypatch.setattr(
        _pricing_fetch, "_lookup_pricing_in_cache", lambda mid: None
    )
    _pricing_fetch._fetch_failed.clear()
    _pricing_fetch._fetch_in_flight.clear()
    return _pricing_fetch


def test_token_usage_pricing_no_request_when_off(
    clean_flags, http_calls: list[str], monkeypatch
) -> None:
    """The admin pricing path also stays cache-only when off."""
    fetch = _fetch_module(monkeypatch)
    clean_flags.setenv("AIRUNNER_PRICING_FETCH_ENABLED", "0")
    try:
        assert fetch._ensure_model_in_cache("vendor/m-off") == {}
    finally:
        fetch._fetch_failed.clear()
    assert http_calls == []


def test_token_usage_pricing_fetches_when_on(
    clean_flags, http_calls: list[str], monkeypatch
) -> None:
    """The admin pricing path fetches when explicitly enabled."""
    fetch = _fetch_module(monkeypatch)
    clean_flags.setenv("AIRUNNER_PRICING_FETCH_ENABLED", "1")
    try:
        assert fetch._ensure_model_in_cache("vendor/m-on") == {}
    finally:
        fetch._fetch_failed.clear()
    assert len(http_calls) == 1
