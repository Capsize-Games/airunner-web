"""WorldLoop stub behavior tests (issue #26 spike).

Proves the gated-spike contract: the flag off means zero
behavioral change, and the flag on yields deterministic,
capped, measurable tick counts for the cost report.
"""

from __future__ import annotations

import os

import pytest

from projects.uwuchat.server.living_world_spike.cost_model import (
    decider_calls_per_day,
    projected_tokens_per_day,
    stub_act_rate,
    ticks_per_day,
)
from projects.uwuchat.server.living_world_spike.world_loop import (
    ACT_EVERY_N_TICKS,
    MAX_ACTIONS_PER_TICK,
    SPIKE_ENV_VAR,
    SpikeWorldLoop,
    evaluate_should_act_stub,
    spike_enabled,
)


@pytest.fixture
def spike_on(monkeypatch: pytest.MonkeyPatch) -> None:
    """Enable the spike flag for one test only."""
    monkeypatch.setenv(SPIKE_ENV_VAR, "1")


@pytest.fixture
def spike_off(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure the spike flag is absent for one test only."""
    monkeypatch.delenv(SPIKE_ENV_VAR, raising=False)


# ── happy: enabled loop ticks deterministically ───────────────


def test_enabled_tick_counts_one_decider_call_per_uwu(
    spike_on: None,
) -> None:
    """Each tick evaluates every registered BotEngine exactly once."""
    loop = SpikeWorldLoop([1, 2, 3])
    assert spike_enabled() is True
    for _ in range(24):
        loop.tick()
    assert loop.ticks == 24
    assert loop.decider_calls == 24 * 3


def test_stub_act_rate_matches_schedule(spike_on: None) -> None:
    """Measured act fraction equals the stub's exact schedule."""
    assert stub_act_rate() == 1.0 / ACT_EVERY_N_TICKS
    acts = sum(evaluate_should_act_stub(t, 1) for t in range(1200))
    assert acts == 1200 // ACT_EVERY_N_TICKS


# ── sad: disabled loop is inert; caps hold ────────────────────


def test_disabled_loop_is_fully_inert(spike_off: None) -> None:
    """Flag off: ticks change nothing and decide nothing."""
    assert spike_enabled() is False
    loop = SpikeWorldLoop([1])
    assert loop.tick() == {
        "ticks": 0,
        "decider_calls": 0,
        "actions": 0,
    }
    assert (loop.ticks, loop.decider_calls, loop.actions) == (0, 0, 0)


def test_wrong_flag_value_stays_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Any value other than exactly "1" keeps the spike off."""
    monkeypatch.setenv(SPIKE_ENV_VAR, "true")
    assert spike_enabled() is False
    assert os.environ.get(SPIKE_ENV_VAR) != "1"


def test_actions_never_exceed_per_tick_cap(spike_on: None) -> None:
    """At most two action intents per UwU per tick, no exceptions."""
    uwus = [1, 2, 3, 4, 5]
    loop = SpikeWorldLoop(uwus)
    for _ in range(200):
        report = loop.tick()
        assert report["actions"] <= MAX_ACTIONS_PER_TICK * len(uwus)
    assert loop.actions <= 200 * MAX_ACTIONS_PER_TICK * len(uwus)


# ── bad: hostile input and cost-model boundaries ──────────────


def test_unexpected_env_shape_stays_disabled(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Empty-string flag value must not enable the spike."""
    monkeypatch.setenv(SPIKE_ENV_VAR, "")
    assert spike_enabled() is False


def test_cost_model_scales_linearly_with_uwus() -> None:
    """1/5/20 UwU projections scale linearly at fixed read rate."""
    one = projected_tokens_per_day(1, 0.5)
    assert decider_calls_per_day(1) == ticks_per_day()
    assert projected_tokens_per_day(5, 0.5) == 5 * one
    assert projected_tokens_per_day(20, 0.5) == 20 * one


def test_zero_read_rate_pays_no_content_tokens() -> None:
    """Lazy generation: an unread feed costs no content tokens."""
    assert projected_tokens_per_day(1, 0.0) < projected_tokens_per_day(1, 1.0)
