"""Cost projection from measured stub counts (issue #26 spike).

Pure arithmetic over the token budget in blueprint §10. No model
is called here. ``decider_calls_per_day`` and ``act_rate`` come
from a measured ``SpikeWorldLoop`` run; token constants come from
the blueprint's cost table (should-act ~100, inner-state ~300,
post content ~500). Dollar cost is intentionally absent: it needs
the operator's per-token price, which this spike does not assume.
"""

from __future__ import annotations

from .world_loop import ACT_EVERY_N_TICKS, ACTIVE_TIER_TICK_SECONDS

SHOULD_ACT_TOKENS = 100
INNER_STATE_TOKENS = 300
INNER_STATE_UPDATES_PER_DAY = 3
POST_CONTENT_TOKENS = 500


def ticks_per_day(tick_seconds: int = ACTIVE_TIER_TICK_SECONDS) -> int:
    """Return whole ticks in one day at the active-tier cadence."""
    return 86400 // tick_seconds


def stub_act_rate() -> float:
    """Return the stub decider's act fraction (measured, exact)."""
    return 1.0 / ACT_EVERY_N_TICKS


def decider_calls_per_day(n_uwus: int) -> int:
    """Return should-act calls/day (one per tick per active UwU)."""
    return ticks_per_day() * n_uwus


def projected_tokens_per_day(n_uwus: int, read_rate: float) -> int:
    """Project tokens/day with lazy content (paid only when read)."""
    ticks = ticks_per_day() * n_uwus
    acts = int(ticks * stub_act_rate())
    decider = ticks * SHOULD_ACT_TOKENS
    inner = n_uwus * INNER_STATE_UPDATES_PER_DAY * INNER_STATE_TOKENS
    content = int(acts * read_rate * POST_CONTENT_TOKENS)
    return decider + inner + content
