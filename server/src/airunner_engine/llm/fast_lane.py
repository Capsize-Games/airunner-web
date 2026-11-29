"""Fast-lane pre-classification for trivial chat turns.

Implements the fast-lane rule from
``plans/chat-turn-latency-fast-lane.md`` §3b (slices 1-2): cheap,
synchronous, pure checks (regex detectors plus the stdlib
complexity scorer) that decide whether one chat turn may skip the
expensive stages — prompt rewrite, RAG/document prep, the cheap
tool-execution stage, mood recompute, and (via the owner marker
below) weather/news fetches and workflow recompiles.

The default threshold reuses the ``TOOL_CLASSIFICATION``
``min_complexity`` value from ``pipeline_defaults.py`` (§5.3);
project overrides of that key apply automatically.

The gate intentionally runs *after* conversation prep in
``handle_request`` (not at the very top): the
retry-with-recent-lookup trigger needs this turn's message
history, which is only attached during conversation prep.
"""

from __future__ import annotations

from typing import Any, Optional

#: Fallback score threshold when pipeline config is unreadable.
#: Mirrors ``PIPELINE_DEFAULTS["TOOL_CLASSIFICATION"]``.
FAST_LANE_SCORE_FALLBACK = 0.25

#: Owner attribute marking a trivial turn for downstream consumers
#: (per-turn weather/news collection, workflow setup).  Always set
#: explicitly per request — never rely on a previous turn's value.
FAST_LANE_ATTR = "_fast_lane_trivial"


def fast_lane_threshold() -> float:
    """Return the trivial-turn complexity threshold.

    Reads the live ``TOOL_CLASSIFICATION`` ``min_complexity`` so
    project overrides apply; falls back to 0.25.  Never raises.
    """
    try:
        from airunner_engine.llm.pipeline_loader import (
            pipeline_config,
        )

        raw = pipeline_config("TOOL_CLASSIFICATION").get(
            "min_complexity", FAST_LANE_SCORE_FALLBACK
        )
        return float(raw)
    except Exception:
        return FAST_LANE_SCORE_FALLBACK


def prompt_complexity(prompt: str) -> float:
    """Return the complexity score for *prompt* in [0.0, 1.0].

    Thin wrapper over ``complexity_scorer.score``.  Never raises.
    """
    try:
        from airunner_engine.llm.complexity_scorer import score

        return float(score(prompt))
    except Exception:
        return 0.0


def matches_simple_detector(prompt: str) -> bool:
    """Return True when a simple/no-tool detector matches *prompt*."""
    mixin = _classifiers()
    return bool(
        mixin._is_simple_greeting_prompt(prompt)
        or mixin._is_simple_no_tool_prompt(prompt)
        or mixin._is_constrained_reply_prompt(prompt)
    )


def has_fast_lane_trigger(
    prompt: str,
    owner: Optional[Any] = None,
) -> bool:
    """Return True when any tool/lookup trigger matches *prompt*.

    Mirrors the trigger half of the auto-classifier: explicit tool
    triggers, the direct single-tool route, and a retry/terse
    follow-up with a recent lookup in history.  Never raises —
    unreadable history degrades to "no retry trigger".
    """
    mixin = _classifiers()
    if _has_explicit_trigger(mixin, prompt):
        return True
    categories, _tool = mixin._detect_simple_tool_route(prompt)
    if categories is not None:
        return True
    return _is_retry_after_lookup(mixin, prompt, owner)


def is_trivial_turn(
    prompt: str, owner: Optional[Any] = None, *,
    complexity: Optional[float] = None,
    threshold: Optional[float] = None,
) -> bool:
    """Return True when *prompt* qualifies for the fast lane.

    Detector match + no trigger + score below threshold.
    Keyword args reuse computed values.  Never raises.
    """
    try:
        if not _no_trigger_detector_match(prompt, owner):
            return False
        return _score_below_threshold(
            prompt, complexity, threshold
        )
    except Exception:
        return False


def mark_fast_lane(owner: Any) -> None:
    """Mark *owner* as serving a trivial fast-lane turn."""
    try:
        setattr(owner, FAST_LANE_ATTR, True)
    except Exception:
        pass


def clear_fast_lane(owner: Any) -> None:
    """Clear any fast-lane mark on *owner* (full lane)."""
    try:
        setattr(owner, FAST_LANE_ATTR, False)
    except Exception:
        pass


def is_fast_lane(owner: Any) -> bool:
    """Return True when *owner* is marked as a fast-lane turn."""
    try:
        return bool(getattr(owner, FAST_LANE_ATTR, False))
    except Exception:
        return False


def _classifiers() -> Any:
    """Return the composed classifier mixin (detectors+patterns)."""
    from airunner_engine.llm.managers.mixins.tool_classification_mixin import (
        ToolClassificationMixin,
    )

    return ToolClassificationMixin


def _no_trigger_detector_match(
    prompt: str,
    owner: Optional[Any],
) -> bool:
    """Return True for a detector match with no trigger firing."""
    if not matches_simple_detector(prompt):
        return False
    return not has_fast_lane_trigger(prompt, owner)


def _has_explicit_trigger(mixin: Any, prompt: str) -> bool:
    """Return True when any explicit tool trigger matches *prompt*."""
    checks = (
        mixin._has_search_trigger_prompt,
        mixin._has_weather_trigger_prompt,
        mixin._has_calendar_trigger_prompt,
        mixin._has_recall_trigger_prompt,
        mixin._has_math_trigger_prompt,
        mixin._is_image_generation_prompt,
    )
    return any(check(prompt) for check in checks)


def _score_below_threshold(
    prompt: str,
    complexity: Optional[float],
    threshold: Optional[float],
) -> bool:
    """Return True when the prompt score is below the threshold."""
    score_val = (
        complexity
        if complexity is not None
        else prompt_complexity(prompt)
    )
    limit = (
        threshold if threshold is not None else fast_lane_threshold()
    )
    return score_val < limit


def _is_retry_after_lookup(
    mixin: Any,
    prompt: str,
    owner: Optional[Any],
) -> bool:
    """Return True for a retry/terse follow-up to a recent lookup."""
    from airunner_engine.llm.managers.mixins.tool_classification_mixin import (
        _is_terse,
    )

    if not (_is_terse(prompt) or mixin._is_retry_phrase(prompt)):
        return False
    try:
        return mixin._recent_lookup_category(owner) is not None
    except Exception:
        return False


__all__ = [
    "FAST_LANE_ATTR",
    "FAST_LANE_SCORE_FALLBACK",
    "clear_fast_lane",
    "fast_lane_threshold",
    "has_fast_lane_trigger",
    "is_fast_lane",
    "is_trivial_turn",
    "mark_fast_lane",
    "matches_simple_detector",
    "prompt_complexity",
]
