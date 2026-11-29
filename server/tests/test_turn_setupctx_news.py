"""Slice 4 (issue #325): TTL caches for news + snapshot."""

from __future__ import annotations

from collections.abc import Iterator
from typing import Any
from unittest.mock import MagicMock

import pytest

from airunner_engine.llm.context import real_world
from airunner_engine.llm.managers.prompt_builder import per_turn_context

_SNAPSHOT = "airunner_engine.extensions.pipeline_contributions"


class _Clock:
    """Controllable monotonic clock for TTL tests."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture()
def clock(monkeypatch: pytest.MonkeyPatch) -> _Clock:
    """Freeze time in both cache modules; yield the clock."""
    frozen = _Clock()
    monkeypatch.setattr(real_world, "monotonic", frozen)
    monkeypatch.setattr(per_turn_context, "monotonic", frozen)
    return frozen


@pytest.fixture(autouse=True)
def _clean_caches() -> Iterator[None]:
    """Clear both TTL caches before and after each test."""
    real_world._NEWS_CACHE.clear()
    per_turn_context._cached_newspaper = None
    per_turn_context._newspaper_fetched_at = 0.0
    yield
    real_world._NEWS_CACHE.clear()
    per_turn_context._cached_newspaper = None
    per_turn_context._newspaper_fetched_at = 0.0


@pytest.fixture()
def _api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    """Provide a FastSearch key so fetches attempt HTTP."""
    monkeypatch.setenv("FASTSEARCH_API_KEY", "test-key")


def _news_response(titles: list[str]) -> MagicMock:
    """Return a stub FastSearch HTTP response."""
    resp = MagicMock()
    resp.json.return_value = {
        "results": [{"title": t} for t in titles]
    }
    resp.raise_for_status.return_value = None
    return resp


def test_repeated_calls_do_zero_http(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch, _api_key: None,
) -> None:
    """A second turn within TTL performs no HTTP."""
    calls: list[str] = []

    def _get(*args: Any, **kwargs: Any) -> MagicMock:
        calls.append("http")
        return _news_response(["Alpha wins", "Beta launches"])

    monkeypatch.setattr("requests.get", _get)
    first = real_world.fetch_news_headlines()
    second = real_world.fetch_news_headlines()
    assert first == ["Alpha wins", "Beta launches"]
    assert second == first
    assert len(calls) == 1


def test_expiry_refetches(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch, _api_key: None,
) -> None:
    """A turn past TTL refetches over HTTP."""
    calls: list[str] = []

    def _get(*args: Any, **kwargs: Any) -> MagicMock:
        calls.append("http")
        return _news_response(["Fresh"])

    monkeypatch.setattr("requests.get", _get)
    assert real_world.fetch_news_headlines() == ["Fresh"]
    clock.now += real_world.NEWS_CACHE_TTL_SECONDS + 1
    assert real_world.fetch_news_headlines() == ["Fresh"]
    assert len(calls) == 2


def test_failure_yields_stale(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch, _api_key: None,
) -> None:
    """An expired entry plus failed refetch yields stale data."""
    import requests

    monkeypatch.setattr(
        "requests.get",
        lambda *a, **k: _news_response(["Stale"]),
    )
    assert real_world.fetch_news_headlines() == ["Stale"]
    clock.now += real_world.NEWS_CACHE_TTL_SECONDS + 1

    def _boom(*args: Any, **kwargs: Any) -> Any:
        raise requests.ConnectionError("down")

    monkeypatch.setattr("requests.get", _boom)
    assert real_world.fetch_news_headlines() == ["Stale"]


@pytest.mark.parametrize(
    "error",
    [
        TimeoutError("t"),
        ConnectionError("c"),
        ValueError("bad json"),
    ],
)
def test_failure_without_cache_yields_empty(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch, _api_key: None,
    error: Exception,
) -> None:
    """Failures with no cache yield [] and never raise."""

    def _boom(*args: Any, **kwargs: Any) -> Any:
        raise error

    monkeypatch.setattr("requests.get", _boom)
    assert real_world.fetch_news_headlines() == []


async def test_async_wrapper_matches_sync(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch, _api_key: None,
) -> None:
    """The async wrapper serves the same cached headlines."""
    calls: list[str] = []

    def _get(*args: Any, **kwargs: Any) -> MagicMock:
        calls.append("http")
        return _news_response(["Async ok"])

    monkeypatch.setattr("requests.get", _get)
    assert real_world.fetch_news_headlines() == ["Async ok"]
    assert await real_world.fetch_news_headlines_async() == [
        "Async ok"
    ]
    assert len(calls) == 1


def test_snapshot_cached_within_ttl(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A second snapshot read within TTL skips extensions."""
    calls: list[str] = []
    monkeypatch.setattr(
        f"{_SNAPSHOT}.newspaper_snapshot",
        lambda: calls.append("ext") or "SNAP",
    )
    first = per_turn_context._try_newspaper_snapshot()
    second = per_turn_context._try_newspaper_snapshot()
    assert (first, second) == ("SNAP", "SNAP")
    assert len(calls) == 1


def test_snapshot_expiry_refetches(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A snapshot read past TTL re-queries extensions."""
    calls: list[str] = []
    monkeypatch.setattr(
        f"{_SNAPSHOT}.newspaper_snapshot",
        lambda: calls.append("ext") or "SNAP",
    )
    per_turn_context._try_newspaper_snapshot()
    clock.now += per_turn_context._NEWSPAPER_TTL_SECONDS + 1
    per_turn_context._try_newspaper_snapshot()
    assert len(calls) == 2


def test_snapshot_failure_yields_stale(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failed snapshot refresh yields the previous snapshot."""
    monkeypatch.setattr(
        f"{_SNAPSHOT}.newspaper_snapshot", lambda: "OLD",
    )
    assert per_turn_context._try_newspaper_snapshot() == "OLD"
    clock.now += per_turn_context._NEWSPAPER_TTL_SECONDS + 1

    def _boom() -> Any:
        raise RuntimeError("loader down")

    monkeypatch.setattr(f"{_SNAPSHOT}.newspaper_snapshot", _boom)
    assert per_turn_context._try_newspaper_snapshot() == "OLD"


def test_snapshot_falsy_result_not_cached(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A missing snapshot re-queries next time (falls to news)."""
    calls: list[str] = []
    monkeypatch.setattr(
        f"{_SNAPSHOT}.newspaper_snapshot",
        lambda: calls.append("ext") or None,
    )
    assert per_turn_context._try_newspaper_snapshot() is None
    assert per_turn_context._try_newspaper_snapshot() is None
    assert len(calls) == 2


def test_snapshot_failure_without_cache_yields_none(
    clock: _Clock, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Snapshot failure with no cache yields None, never raises."""

    def _boom() -> Any:
        raise RuntimeError("loader down")

    monkeypatch.setattr(f"{_SNAPSHOT}.newspaper_snapshot", _boom)
    assert per_turn_context._try_newspaper_snapshot() is None
