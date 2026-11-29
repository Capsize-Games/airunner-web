"""Unit tests for fast-lane threshold config and owner marker.

Covers the §5.3 threshold reuse (``TOOL_CLASSIFICATION``
``min_complexity``) and the mark/clear/read owner marker that
downstream fast-lane consumers rely on.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from airunner_engine.llm import fast_lane
from airunner_engine.llm.fast_lane import (
    clear_fast_lane,
    fast_lane_threshold,
    is_fast_lane,
    mark_fast_lane,
)


def test_threshold_matches_pipeline_config() -> None:
    """The gate threshold must equal the live config value."""
    from airunner_engine.llm.pipeline_loader import pipeline_config

    expected = pipeline_config("TOOL_CLASSIFICATION").get(
        "min_complexity", 0.25
    )
    assert fast_lane_threshold() == float(expected)


def test_pipeline_default_threshold_is_quarter() -> None:
    """The §5.3 dead-config value the plan reuses is 0.25."""
    from airunner_engine.llm.pipeline_defaults import (
        PIPELINE_DEFAULTS,
    )

    assert PIPELINE_DEFAULTS["TOOL_CLASSIFICATION"][
        "min_complexity"
    ] == pytest.approx(0.25)


def test_threshold_override_and_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Project overrides apply; unreadable config falls back."""
    monkeypatch.setattr(
        "airunner_engine.llm.pipeline_loader.pipeline_config",
        lambda key: {"min_complexity": 0.42},
    )
    assert fast_lane_threshold() == pytest.approx(0.42)

    def _boom(key: str) -> Any:
        raise RuntimeError("config unavailable")

    monkeypatch.setattr(
        "airunner_engine.llm.pipeline_loader.pipeline_config",
        _boom,
    )
    assert fast_lane_threshold() == pytest.approx(0.25)
    assert isinstance(fast_lane.FAST_LANE_SCORE_FALLBACK, float)


def test_marker_round_trip() -> None:
    """mark/clear/is_fast_lane behave, defaulting to False."""
    owner = SimpleNamespace()
    assert not is_fast_lane(owner)
    mark_fast_lane(owner)
    assert is_fast_lane(owner)
    clear_fast_lane(owner)
    assert not is_fast_lane(owner)


def test_marker_attr_name_is_stable() -> None:
    """Downstream consumers rely on the documented attr name."""
    owner = SimpleNamespace()
    mark_fast_lane(owner)
    assert getattr(owner, fast_lane.FAST_LANE_ATTR) is True


def test_minimal_tier_name_and_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The pinned name is the first tier; fallback is 'minimal'."""
    from airunner_engine.llm.managers.mixins \
        .generation_execution_support import _generate as gen
    from airunner_engine.llm.pipeline_loader import pipeline_config

    first = pipeline_config("DIALOGUE")["tiers"][0]
    assert gen._minimal_tier_name() == str(first["name"])

    def _boom(key: str) -> Any:
        raise RuntimeError("config unavailable")

    monkeypatch.setattr(gen, "pipeline_config", _boom)
    assert gen._minimal_tier_name() == "minimal"


def _patch_user_data(
    monkeypatch: pytest.MonkeyPatch, user_data: Any
) -> None:
    """Stub Conversation with fixed user_data."""
    conv = SimpleNamespace(user_data=user_data)
    objects = SimpleNamespace(
        get=lambda cid: conv, update=lambda *a, **k: None
    )
    import airunner_engine.database.models.conversation as conv_mod

    monkeypatch.setattr(conv_mod, "Conversation",
                        SimpleNamespace(objects=objects))


def test_persisted_mood_payload_edge_cases(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing conversation/mood shapes degrade to None/defaults."""
    from airunner_engine.llm.managers.mixins \
        .generation_execution_support import _generate as gen

    owner = SimpleNamespace(_workflow_manager=None)
    assert gen._persisted_mood_payload(owner) is None

    owner._workflow_manager = SimpleNamespace(_conversation_id=7)
    _patch_user_data(monkeypatch, {})
    assert gen._persisted_mood_payload(owner) is None
    _patch_user_data(monkeypatch, {"current_mood": "glad"})
    assert gen._persisted_mood_payload(owner) is None
    _patch_user_data(monkeypatch, {"current_mood": {"mood": "ok"}})
    assert gen._persisted_mood_payload(owner) == {
        "mood": "ok", "emoji": "😐", "kaomoji": "(｡◕ᴗ◕｡)",
    }
