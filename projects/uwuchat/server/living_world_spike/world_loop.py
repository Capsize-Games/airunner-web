"""WorldLoop tick + BotEngine stub (issue #26 spike, throwaway).

Deterministic stand-in for the blueprint's WorldLoop (§3): a tick
evaluates one BotEngine per UwU through a stub ``should-act``
decider (standing in for the haiku-class ~100-token call) and
records at most ``MAX_ACTIONS_PER_TICK`` action intents per UwU
per tick. Action intents stay in memory; nothing is pushed to a
client, written to a database, or sent to any model. The loop
does nothing at all unless explicitly enabled via the
``UWUCHAT_LIVING_WORLD_SPIKE=1`` environment variable.
"""

from __future__ import annotations

import os

SPIKE_ENV_VAR = "UWUCHAT_LIVING_WORLD_SPIKE"

MAX_ACTIONS_PER_TICK = 2

ACTIVE_TIER_TICK_SECONDS = 300

ACT_EVERY_N_TICKS = 12


def spike_enabled() -> bool:
    """Return True only when the spike is explicitly enabled."""
    return os.environ.get(SPIKE_ENV_VAR) == "1"


def evaluate_should_act_stub(tick_index: int, uwu_id: int) -> bool:
    """Deterministic stand-in for the cheap should-act model call."""
    return (tick_index + uwu_id) % ACT_EVERY_N_TICKS == 0


class SpikeWorldLoop:
    """In-memory WorldLoop stub; inert unless explicitly enabled."""

    def __init__(self, uwu_ids: list[int]) -> None:
        """Record the registry; start no timers or threads."""
        self._uwu_ids = list(uwu_ids)
        self.ticks = 0
        self.decider_calls = 0
        self.actions = 0

    def tick(self) -> dict[str, int]:
        """Run one tick; return counts (all zero when disabled)."""
        if not spike_enabled():
            return {"ticks": 0, "decider_calls": 0, "actions": 0}
        acted = 0
        for uwu_id in self._uwu_ids:
            self.decider_calls += 1
            if evaluate_should_act_stub(self.ticks, uwu_id):
                acted += 1
        acted = min(acted, MAX_ACTIONS_PER_TICK * len(self._uwu_ids))
        self.actions += acted
        self.ticks += 1
        return {
            "ticks": 1,
            "decider_calls": len(self._uwu_ids),
            "actions": acted,
        }
