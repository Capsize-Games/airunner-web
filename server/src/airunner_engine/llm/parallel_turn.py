"""Feature flag for parallel-turn fan-out (plan §3c).

The parallel path is OFF by default: overlapping the rewrite vs
classification calls (F1) and mood vs setup (F3) burns more tokens
than the sequential path, so an operator must opt in explicitly.

Mirrors ``fast_tool_classifier.config.is_fast_classifier_enabled``:
an ``AIRUNNER_PARALLEL_TURN`` env override wins, otherwise the
``PARALLEL_TURN`` pipeline key decides.  Consult this helper —
never raw ``is_enabled``, which defaults missing keys to True.
"""

from __future__ import annotations

import os

ENV_VAR = "AIRUNNER_PARALLEL_TURN"
_PIPELINE_SECTION = "PARALLEL_TURN"
_PIPELINE_KEY = "enabled"


def is_parallel_turn_enabled() -> bool:
    """Return True only when parallel turns are explicitly enabled."""
    raw = os.environ.get(ENV_VAR, "").strip().lower()
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    try:
        from airunner_engine.llm.pipeline_loader import (
            pipeline_config,
        )

        return bool(
            pipeline_config(_PIPELINE_SECTION).get(
                _PIPELINE_KEY, False
            )
        )
    except Exception:
        return False


__all__ = ["ENV_VAR", "is_parallel_turn_enabled"]
