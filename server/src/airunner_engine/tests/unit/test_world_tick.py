"""Unit tests for the lean world-tick driver (issue #205, Phase 1).

All collaborators are fakes: no database, no LLM calls, no network.
"""

from __future__ import annotations

import datetime
from types import SimpleNamespace
from typing import Any

from airunner_engine.llm.world_tick import (
    TIER_ACTIVE,
    TIER_DORMANT,
    TIER_FROZEN,
    TIER_QUIET,
    absence_seconds,
    resolve_tier,
    should_tick,
    tier_interval_seconds,
)
from airunner_engine.llm.world_tick_driver import WorldTickDriver
from airunner_engine.llm.world_tick_loop import WorldTickLoop

_NOW = datetime.datetime(2026, 10, 10, 12, 0, 0)


def _bot(
    bot_id: int = 7,
    last_tick_at: Any = None,
) -> SimpleNamespace:
    """Return a fake chatbot carrying only tick columns."""
    return SimpleNamespace(id=bot_id, last_tick_at=last_tick_at)


def _driver(
    bots: list,
    last_msg: Any = None,
    handlers: Any = None,
) -> tuple[WorldTickDriver, list]:
    """Return a driver wired to fakes plus the saved-tick log."""
    saved: list = []

    def _save(bot_id: int, tier: str, now: Any) -> None:
        saved.append((bot_id, tier, now))

    driver = WorldTickDriver(
        handlers=handlers,
        load_chatbots=lambda: list(bots),
        save_tick=_save,
        last_message_at=lambda bot_id: last_msg,
        clock=lambda: _NOW,
    )
    return driver, saved


class TestAbsenceSeconds:
    """Tests for absence_seconds."""

    def test_none_is_infinite(self) -> None:
        """A chatbot never messaged counts as infinitely absent."""
        assert absence_seconds(None, _NOW) == float("inf")

    def test_elapsed(self) -> None:
        """Elapsed seconds grow with age of the last message."""
        last = _NOW - datetime.timedelta(hours=2)
        assert absence_seconds(last, _NOW) == 3600 * 2

    def test_future_clamps_to_zero(self) -> None:
        """A future timestamp never yields negative absence."""
        last = _NOW + datetime.timedelta(hours=1)
        assert absence_seconds(last, _NOW) == 0.0


class TestResolveTier:
    """Tests for resolve_tier boundaries."""

    def test_active_under_one_week(self) -> None:
        """Under 7 days absent resolves to active."""
        assert resolve_tier(6 * 86400.0) == TIER_ACTIVE

    def test_quiet_under_three_months(self) -> None:
        """7 days to 90 days resolves to quiet."""
        assert resolve_tier(30 * 86400.0) == TIER_QUIET

    def test_dormant_under_six_months(self) -> None:
        """90 days to 180 days resolves to dormant."""
        assert resolve_tier(120 * 86400.0) == TIER_DORMANT

    def test_frozen_beyond_six_months(self) -> None:
        """Beyond 180 days resolves to frozen."""
        assert resolve_tier(200 * 86400.0) == TIER_FROZEN

    def test_never_messaged_is_frozen(self) -> None:
        """Infinite absence resolves to frozen, not active."""
        assert resolve_tier(float("inf")) == TIER_FROZEN


class TestTierIntervals:
    """Tests for tier_interval_seconds."""

    def test_active_is_five_minutes(self) -> None:
        """Active tier ticks every 300 seconds."""
        assert tier_interval_seconds(TIER_ACTIVE) == 300.0

    def test_quiet_is_six_hours(self) -> None:
        """Quiet tier ticks every 6 hours."""
        assert tier_interval_seconds(TIER_QUIET) == 21600.0

    def test_dormant_is_daily(self) -> None:
        """Dormant tier ticks every 24 hours."""
        assert tier_interval_seconds(TIER_DORMANT) == 86400.0

    def test_frozen_never_ticks(self) -> None:
        """Frozen tier has no interval."""
        assert tier_interval_seconds(TIER_FROZEN) is None


class TestShouldTick:
    """Tests for should_tick gating."""

    def test_never_ticked_ticks(self) -> None:
        """A missing last_tick_at always ticks (except frozen)."""
        assert should_tick(None, TIER_ACTIVE, _NOW) is True

    def test_frozen_never_ticks(self) -> None:
        """Frozen tier never ticks even when never ticked."""
        assert should_tick(None, TIER_FROZEN, _NOW) is False

    def test_recent_tick_skips(self) -> None:
        """A tick inside the interval is skipped."""
        last = _NOW - datetime.timedelta(seconds=60)
        assert should_tick(last, TIER_ACTIVE, _NOW) is False

    def test_elapsed_interval_ticks(self) -> None:
        """A tick past the interval proceeds."""
        last = _NOW - datetime.timedelta(seconds=301)
        assert should_tick(last, TIER_ACTIVE, _NOW) is True


class TestTickChatbot:
    """Tests for WorldTickDriver.tick_chatbot with fakes."""

    def test_due_bot_ticks_and_saves_columns(self) -> None:
        """A due bot ticks, saves id/tier/now, and reports active."""
        driver, saved = _driver([], last_msg=_NOW)
        result = driver.tick_chatbot(_bot())
        assert result.ticked is True
        assert result.tier == TIER_ACTIVE
        assert saved == [(7, TIER_ACTIVE, _NOW)]

    def test_recent_bot_skips_without_saving(self) -> None:
        """A recently ticked bot skips and saves nothing."""
        driver, saved = _driver([], last_msg=_NOW)
        last = _NOW - datetime.timedelta(seconds=10)
        result = driver.tick_chatbot(_bot(last_tick_at=last))
        assert result.ticked is False
        assert result.skipped_reason == "interval_not_elapsed"
        assert saved == []

    def test_frozen_bot_skips_without_saving(self) -> None:
        """A long-absent bot is frozen and saves nothing."""
        old = _NOW - datetime.timedelta(days=200)
        driver, saved = _driver([], last_msg=old)
        result = driver.tick_chatbot(_bot())
        assert result.ticked is False
        assert result.tier == TIER_FROZEN
        assert result.skipped_reason == "frozen"
        assert saved == []

    def test_handler_runs_and_counts(self) -> None:
        """Registered handlers run once per tick and are counted."""
        seen: list = []
        driver, _ = _driver([], last_msg=_NOW, handlers=[seen.append])
        result = driver.tick_chatbot(_bot())
        assert seen and seen[0].id == 7
        assert result.handlers_run == 1
        assert result.handler_errors == 0

    def test_handler_error_isolated(self) -> None:
        """A failing handler is counted, not raised; tick saves."""
        def _boom(bot: Any) -> None:
            raise RuntimeError("boom")

        driver, saved = _driver(
            [], last_msg=_NOW, handlers=[_boom]
        )
        result = driver.tick_chatbot(_bot())
        assert result.ticked is True
        assert result.handler_errors == 1
        assert len(saved) == 1

    def test_register_handler_is_phase2_seam(self) -> None:
        """Handlers can be added after construction."""
        driver, _ = _driver([], last_msg=_NOW)
        driver.register_handler(lambda bot: None)
        result = driver.tick_chatbot(_bot())
        assert result.handlers_run == 1


class TestTickOnce:
    """Tests for WorldTickDriver.tick_once aggregation."""

    def test_mixed_bots_aggregate(self) -> None:
        """Due bots tick and recent ones skip in one pass."""
        recent = _NOW - datetime.timedelta(seconds=10)
        bots = [_bot(1), _bot(2, last_tick_at=recent)]
        driver, saved = _driver(bots, last_msg=_NOW)
        results = driver.tick_once()
        assert [r.ticked for r in results] == [True, False]
        assert [s[0] for s in saved] == [1]


class TestWorldTickLoop:
    """Tests for WorldTickLoop lifecycle (no timing asserts)."""

    async def test_start_stop_lifecycle(self) -> None:
        """Start schedules, stop cancels, double-stop is safe."""
        loop = WorldTickLoop(WorldTickDriver(), 3600.0)
        assert loop.running is False
        loop.start()
        assert loop.running is True
        loop.stop()
        assert loop.running is False
        loop.stop()

    def test_tick_once_delegates_to_driver(self) -> None:
        """Loop tick_once returns the driver's results."""
        driver, _ = _driver([_bot()], last_msg=_NOW)
        loop = WorldTickLoop(driver)
        results = loop.tick_once()
        assert len(results) == 1
        assert results[0].ticked is True

    async def test_background_pass_ticks(self) -> None:
        """The background task performs a pass after the interval."""
        import asyncio

        driver, saved = _driver([_bot()], last_msg=_NOW)
        loop = WorldTickLoop(driver, interval_seconds=0.01)
        loop.start()
        try:
            for _ in range(100):
                if saved:
                    break
                await asyncio.sleep(0.01)
        finally:
            loop.stop()
        assert saved, "background loop performed no pass"
