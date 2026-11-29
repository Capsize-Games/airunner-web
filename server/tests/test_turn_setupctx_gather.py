"""Slice 5 (issue #327): weather/news fetches overlap (F2)."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Iterator
from contextlib import ExitStack
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from airunner_engine.contract_enums import LLMActionType
from airunner_engine.llm.managers.prompt_builder import per_turn_context
from airunner_engine.llm.managers.prompt_builder.per_turn_context import (
    collect_per_turn_context,
)

_WS = "airunner_engine.services.weather_service"
_RW = "airunner_engine.llm.context.real_world"
_POLICY = "airunner_engine.downloads.policy"
_SNAPSHOT = "airunner_engine.extensions.pipeline_contributions"

_QUIET_PARTS = (
    "_preflight_part",
    "_datetime_part",
    "_temporal_gap_part",
    "_bridge_part",
    "_mood_part",
    "_user_identity_part",
    "_language_part",
    "_curiosity_part",
    "_productivity_part",
)


@pytest.fixture(autouse=True)
def _clean_snapshot_cache() -> Iterator[None]:
    """Clear the snapshot TTL cache around each test."""
    per_turn_context._cached_newspaper = None
    per_turn_context._newspaper_fetched_at = 0.0
    yield
    per_turn_context._cached_newspaper = None
    per_turn_context._newspaper_fetched_at = 0.0


def _weather_payload() -> dict[str, Any]:
    """Return a minimal Open-Meteo-style weather payload."""
    return {
        "temperature": 72,
        "temperature_unit": "°F",
        "precipitation": 0,
        "snowfall": 0,
        "rain": 0,
        "wind_speed": 5,
        "wind_gusts": 9,
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "forecast_text": "Clear skies.",
    }


def _owner() -> SimpleNamespace:
    """Return a stub owner with weather + news enabled."""
    chatbot = SimpleNamespace(
        use_weather_prompt=True,
        is_system_bot=True,
        location={
            "latitude": 40.0,
            "longitude": -75.0,
            "city": "Phila",
            "timezone": "UTC",
        },
    )
    user = SimpleNamespace(
        latitude=40.0,
        longitude=-75.0,
        unit_system="imperial",
        preferred_language="en",
        id=1,
    )
    return SimpleNamespace(
        chatbot=chatbot,
        user=user,
        llm_request=None,
        _preflight_result=None,
    )


async def _collect_with_stubs(
    owner: SimpleNamespace,
    delay: float,
    headlines: list[str] | None = None,
) -> str:
    """Collect context with delayed weather/news fetch stubs."""
    news = headlines if headlines is not None else [
        "Alpha wins", "Beta launches",
    ]

    async def _weather(*args: Any, **kwargs: Any) -> dict[str, Any]:
        await asyncio.sleep(delay)
        return _weather_payload()

    async def _news(n: int = 4) -> list[str]:
        await asyncio.sleep(delay)
        return list(news)

    stack = ExitStack()
    for name in _QUIET_PARTS:
        stack.enter_context(
            patch.object(per_turn_context, name, return_value=None)
        )
    stack.enter_context(
        patch(f"{_WS}.fetch_weather_async", new=_weather)
    )
    stack.enter_context(patch(f"{_RW}.fetch_news_headlines_async",
                              new=_news))
    stack.enter_context(
        patch(f"{_POLICY}.is_openmeteo_allowed", return_value=True)
    )
    stack.enter_context(
        patch(f"{_SNAPSHOT}.newspaper_snapshot", return_value=None)
    )
    with stack:
        return await collect_per_turn_context(owner, LLMActionType.CHAT)


async def test_fetches_overlap() -> None:
    """Three delayed fetches finish well under their sum."""
    delay = 0.3
    # Warm-up: string-target patches lazily import heavy modules on
    # first use, which would otherwise land inside the timed region
    # when this file runs first in the process.
    await _collect_with_stubs(_owner(), 0.0)
    started = time.perf_counter()
    result = await _collect_with_stubs(_owner(), delay)
    elapsed = time.perf_counter() - started
    assert elapsed < 3 * delay - 0.15
    assert "[What I perceive in your world right now]" in result
    assert "[My weather right now" in result
    assert "[World news today]" in result
    assert "- Alpha wins" in result


async def test_gather_preserves_part_order() -> None:
    """Gathered parts keep weather, bot-weather, news order."""
    result = await _collect_with_stubs(_owner(), 0.0)
    user_at = result.index("[What I perceive")
    bot_at = result.index("[My weather right now")
    news_at = result.index("[World news today]")
    assert user_at < bot_at < news_at


async def test_snapshot_short_circuits_headlines() -> None:
    """A snapshot serves news without touching headlines."""
    calls: list[str] = []

    async def _news(n: int = 4) -> list[str]:
        calls.append("headlines")
        return ["unused"]

    stack = ExitStack()
    for name in _QUIET_PARTS:
        stack.enter_context(
            patch.object(per_turn_context, name, return_value=None)
        )
    stack.enter_context(
        patch(f"{_RW}.fetch_news_headlines_async", new=_news)
    )
    stack.enter_context(
        patch(f"{_SNAPSHOT}.newspaper_snapshot",
              return_value="SNAP")
    )
    owner = _owner()
    owner.chatbot.use_weather_prompt = False
    with stack:
        result = await collect_per_turn_context(
            owner, LLMActionType.CHAT,
        )
    assert "[World today]\nSNAP" in result
    assert calls == []


async def test_empty_headlines_yield_no_news_part() -> None:
    """No snapshot plus no headlines contributes no news block."""
    result = await _collect_with_stubs(_owner(), 0.0, headlines=[])
    assert "[World" not in result
