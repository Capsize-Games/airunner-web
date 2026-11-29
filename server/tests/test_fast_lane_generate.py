"""Turn-level tests for the fast lane in do_generate.

Drives the real ``do_generate`` with a stub owner and stubbed
heavy collaborators: trivial turns must pin the minimal tier and
reuse the persisted mood (no recompute), while keeping turn
scores; non-trivial turns must behave exactly as before.
"""

from __future__ import annotations

import logging
from types import SimpleNamespace
from typing import Any

import pytest

from airunner_engine.contract_enums import LLMActionType
from airunner_engine.llm.complexity_scorer import (
    classify as complexity_classify,
)
from airunner_engine.llm.fast_lane import (
    is_fast_lane,
    prompt_complexity,
)
from airunner_engine.llm.managers.mixins.generation_execution_support import (
    _generate as gen,
)

PIN_PROMPT = (
    "tell me another one about photosynthesis, mitochondria, "
    "and the genome, because biology is amazing and wonderful"
)
NON_TRIVIAL = ("search for the latest news about artificial "
               "intelligence research")
FRESH_MOOD = {"mood": "fresh", "emoji": "X", "kaomoji": "(x)"}
STORED_MOOD = {"mood": "happy", "emoji": "Y", "kaomoji": "(y)"}


class FakeOwner:
    """Minimal stub owner for do_generate."""

    def __init__(self) -> None:
        """Set neutral defaults."""
        self.logger = logging.getLogger("test_fast_lane_gen")
        self._call_chain_id: Any = None
        self._memory: Any = None
        self._chat_model = SimpleNamespace(model_name="orig")
        self._workflow_manager: Any = None
        self._event_sink: Any = None
        self._current_request_id = "req-1"


_NOOP_STAGES = (
    "moderate_output",
    "_maybe_schedule_extraction",
    "_maybe_schedule_curiosity",
    "_schedule_mid_session_tasks",
    "maybe_summarize_checkpoint",
    "touch_session_last_message_at",
)


def _patch_noop_stages(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stub side-effect stages with no-ops and canned replies."""
    monkeypatch.setattr(gen, "invalid_model_path_response",
                        lambda owner: None)
    monkeypatch.setattr(gen, "ensure_workflow_manager_ready",
                        lambda owner: None)
    monkeypatch.setattr(gen, "executed_tools_from_workflow",
                        lambda wm: [])
    monkeypatch.setattr(gen, "finalize_generation",
                        lambda *a: {"response": "hi", "tools": []})
    for name in _NOOP_STAGES:
        monkeypatch.setattr(gen, name, lambda *a: None)
    monkeypatch.setattr(
        "airunner_engine.llm.interjection_engine."
        "maybe_schedule_interjection",
        lambda *a: None,
    )


def _patch_recording_stages(monkeypatch: pytest.MonkeyPatch,
                            moods: list[str], models: list[str]) -> None:
    """Stub mood/setup/stream with recording fakes."""

    async def fake_setup(owner: Any, *args: Any) -> str:
        return ""

    def fake_stream(owner: Any, *args: Any) -> dict:
        models.append(owner._chat_model.model_name)
        return {"messages": []}

    def fake_mood(owner: Any, call_chain_id: Any = None) -> dict:
        moods.append("mood")
        return dict(FRESH_MOOD)

    monkeypatch.setattr(gen, "_update_and_emit_mood", fake_mood)
    monkeypatch.setattr(gen, "setup_generation_workflow", fake_setup)
    monkeypatch.setattr(gen, "run_generation_stream", fake_stream)


async def _run_generate(
    monkeypatch: pytest.MonkeyPatch, prompt: str, owner: FakeOwner
) -> tuple[list[str], list[str], dict]:
    """Run do_generate fully stubbed; return calls, models, result."""
    mood_calls: list[str] = []
    seen_models: list[str] = []
    _patch_noop_stages(monkeypatch)
    _patch_recording_stages(monkeypatch, mood_calls, seen_models)
    result = await gen.do_generate(owner, prompt, LLMActionType.CHAT)
    return mood_calls, seen_models, result


def _watch(owner: FakeOwner, caplog: pytest.LogCaptureFixture) -> None:
    """Attach caplog's handler directly to the owner logger.

    First DB access in a process reconfigures root logging,
    which silently detaches pure caplog capture; a direct
    handler is immune to that.
    """
    owner.logger.addHandler(caplog.handler)
    owner.logger.setLevel(logging.DEBUG)


def _patch_conversation(
    monkeypatch: pytest.MonkeyPatch, user_data: Any
) -> None:
    """Stub Conversation with fixed user_data."""

    class FakeObjects:
        def get(self, conv_id: int) -> Any:
            return SimpleNamespace(user_data=user_data)

        def update(self, *args: Any, **kwargs: Any) -> None:
            return None

    class FakeConversation:
        objects = FakeObjects()

    import airunner_engine.database.models.conversation as conv_mod

    monkeypatch.setattr(conv_mod, "Conversation", FakeConversation)


async def test_trivial_pins_minimal_tier(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A trivial turn generates on the pinned minimal tier model."""
    from airunner_engine.llm.pipeline_loader import pipeline_config

    owner = FakeOwner()
    _watch(owner, caplog)
    first = pipeline_config("DIALOGUE")["tiers"][0]
    tier_name, tier_model = str(first["name"]), first["model"]

    _, models, result = await _run_generate(
        monkeypatch, PIN_PROMPT, owner
    )

    assert result == {"response": "hi", "tools": []}
    assert owner._complexity_tier == tier_name
    assert models == [tier_model]
    assert owner._chat_model.model_name == "orig"
    assert f"tier pinned to {tier_name}" in caplog.text


async def test_trivial_skips_mood_keeps_scores(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A trivial turn skips mood recompute but keeps turn scores."""
    owner = FakeOwner()
    _watch(owner, caplog)

    calls, _, _ = await _run_generate(
        monkeypatch, PIN_PROMPT, owner
    )

    assert calls == []
    assert owner._complexity_score == pytest.approx(
        prompt_complexity(PIN_PROMPT)
    )
    assert "[FAST LANE]" in caplog.text


async def test_non_trivial_uses_scored_tier_and_mood(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A full-lane turn recomputes mood and uses its scored tier."""
    owner = FakeOwner()
    _watch(owner, caplog)

    calls, _, _ = await _run_generate(
        monkeypatch, NON_TRIVIAL, owner
    )

    assert calls == ["mood"]
    assert owner._complexity_tier == complexity_classify(
        NON_TRIVIAL)[1]
    assert owner._current_mood == "fresh"
    assert "[FAST LANE]" not in caplog.text
    assert not is_fast_lane(owner)


async def test_trivial_reuses_stored_mood(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """A trivial turn adopts the stored mood without recompute."""
    _patch_conversation(monkeypatch, {"current_mood": dict(
        STORED_MOOD)})
    owner = FakeOwner()
    _watch(owner, caplog)
    owner._workflow_manager = SimpleNamespace(_conversation_id=7)

    calls, _, _ = await _run_generate(monkeypatch, "yo", owner)

    assert calls == []
    assert owner._current_mood == "happy"
    assert owner._current_emoji == "Y"
    assert owner._current_kaomoji == "(y)"
    assert "reused from conversation" in caplog.text


async def test_trivial_moodless_continues(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """No stored mood degrades to a moodless turn, like a gate-off."""
    _patch_conversation(monkeypatch, {})
    owner = FakeOwner()
    _watch(owner, caplog)
    owner._workflow_manager = SimpleNamespace(_conversation_id=7)

    calls, _, result = await _run_generate(
        monkeypatch, "yo", owner
    )

    assert result == {"response": "hi", "tools": []}
    assert calls == []
    assert not hasattr(owner, "_current_mood")
    assert "unavailable, continuing without" in caplog.text



