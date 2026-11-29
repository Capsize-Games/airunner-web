"""Slice 7 (issue #330): F3 mood/setup overlap + mood trigger.

Covers the parallel-turn fan-out of mood recompute vs workflow
setup (toggle on = overlapped with the fresh mood block spliced
over the snapshotted one; toggle off = today's order), the
explicit mood payload in collect_per_turn_context, and honoring
the INTRA_SESSION_MOOD session_end trigger.
"""

from __future__ import annotations

import asyncio
import logging
import time
from contextlib import ExitStack
from types import SimpleNamespace
from typing import Any, Optional
from unittest.mock import patch

import pytest

from airunner_engine.contract_enums import LLMActionType
from airunner_engine.llm.managers.prompt_builder import per_turn_context
from airunner_engine.llm.managers.prompt_builder.per_turn_context import (
    collect_per_turn_context,
    mood_block_for,
)
from airunner_engine.llm.managers.mixins.generation_execution_support import (
    _generate as gen,
)
from airunner_engine.llm.managers.mixins.generation_execution_support import (
    _mood as mood_mod,
)

NON_TRIVIAL = ("search for the latest news about artificial "
               "intelligence research")
FRESH_MOOD = {"mood": "ecstatic", "emoji": "E", "kaomoji": "(e)"}
STALE_CTX = "stale context without fresh mood"

_QUIET_PARTS = (
    "_preflight_part",
    "_datetime_part",
    "_temporal_gap_part",
    "_bridge_part",
    "_user_identity_part",
    "_language_part",
    "_curiosity_part",
    "_productivity_part",
)

_NOOP_STAGES = (
    "moderate_output",
    "_maybe_schedule_extraction",
    "_maybe_schedule_curiosity",
    "_schedule_mid_session_tasks",
    "maybe_summarize_checkpoint",
    "touch_session_last_message_at",
)


class FakeOwner:
    """Minimal stub owner for do_generate."""

    def __init__(self) -> None:
        """Set neutral defaults."""
        self.logger = logging.getLogger("test_parallel_turn_f3")
        self._call_chain_id: Any = None
        self._memory: Any = None
        self._chat_model = SimpleNamespace(model_name="orig")
        self._workflow_manager: Any = SimpleNamespace(
            _conversation_id=7,
            _per_turn_context=None,
        )
        self._event_sink: Any = None
        self._current_request_id = "req-1"
        self.llm_settings = SimpleNamespace(use_chatbot_mood=True)
        self.chatbot = SimpleNamespace(
            botname="bot", use_mood=True, id=3,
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


def _patch_conversation(monkeypatch: pytest.MonkeyPatch) -> None:
    """Stub Conversation with empty user_data."""

    class FakeObjects:
        def get(self, conv_id: int) -> Any:
            return SimpleNamespace(
                id=conv_id, session_id=9, user_data={},
            )

        def update(self, *a: Any, **k: Any) -> None:
            return None

    class FakeConversation:
        objects = FakeObjects()

    import airunner_engine.database.models.conversation as conv_mod

    monkeypatch.setattr(conv_mod, "Conversation", FakeConversation)


def _quiet_collect(monkeypatch: pytest.MonkeyPatch) -> None:
    """Quiet every collect part except the mood block."""

    async def _no_sky(o: Any, a: LLMActionType) -> tuple:
        return (None, None, None)

    for name in _QUIET_PARTS:
        monkeypatch.setattr(
            per_turn_context, name, lambda *a: None,
        )
    monkeypatch.setattr(
        per_turn_context, "_gather_sky_parts", _no_sky,
    )


def _patch_mood_env(
    monkeypatch: pytest.MonkeyPatch,
    cfg: dict[str, Any],
    calls: list[str],
    turn_count: int = 5,
) -> None:
    """Stub the mood gate's config, DB, and LLM collaborators."""
    import airunner_engine.llm.pipeline_loader as loader
    import airunner_engine.llm.rolling_compressor as roller
    import airunner_engine.llm.mood as mood_pkg

    monkeypatch.setattr(loader, "is_enabled", lambda key: True)
    monkeypatch.setattr(loader, "pipeline_config", lambda key: cfg)
    monkeypatch.setattr(roller, "_count_assistant_turns",
                        lambda sid: turn_count)

    def _fake_update(
        chatbot: Any, conv: Any, call_chain_id: Any = None,
    ) -> dict[str, Any]:
        calls.append("update_mood_sync")
        return dict(FRESH_MOOD)

    monkeypatch.setattr(mood_pkg, "update_mood_sync", _fake_update)
    _patch_conversation(monkeypatch)


def _mood_owner() -> SimpleNamespace:
    """Return a stub owner that passes every mood pre-gate."""
    return SimpleNamespace(
        logger=logging.getLogger("test_parallel_turn_f3"),
        chatbot=SimpleNamespace(botname="bot"),
        _workflow_manager=SimpleNamespace(_conversation_id=7),
    )


def _mood_test_owner() -> SimpleNamespace:
    """Return a stub owner with stale mood attrs, gate enabled."""
    return SimpleNamespace(
        logger=logging.getLogger("test_parallel_turn_f3"),
        llm_settings=SimpleNamespace(use_chatbot_mood=True),
        chatbot=SimpleNamespace(botname="bot", use_mood=True),
        _current_mood="stale",
        _current_emoji="S",
    )


# ── Mood trigger (§5.1) ──────────────────────────────────────

def test_session_end_trigger_skips_recompute(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """trigger=session_end skips per-turn recompute entirely."""
    calls: list[str] = []
    _patch_mood_env(
        monkeypatch,
        {"trigger": "session_end", "interval_turns": 5},
        calls,
    )
    result = mood_mod._update_and_emit_mood(_mood_owner(), None)
    assert result is None
    assert calls == []


def test_interval_trigger_recomputes_on_interval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A non-session_end trigger keeps interval recompute."""
    calls: list[str] = []
    _patch_mood_env(
        monkeypatch,
        {"trigger": "interval", "interval_turns": 5},
        calls,
        turn_count=5,
    )
    result = mood_mod._update_and_emit_mood(_mood_owner(), None)
    assert result == FRESH_MOOD
    assert calls == ["update_mood_sync"]


def test_missing_trigger_keeps_interval_gating(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """No trigger key (shipped default) keeps interval gating."""
    calls: list[str] = []
    _patch_mood_env(
        monkeypatch, {"interval_turns": 5}, calls, turn_count=3,
    )
    result = mood_mod._update_and_emit_mood(_mood_owner(), None)
    assert result is None
    assert calls == []


def test_session_end_consumer_is_wired(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The summarizer cascade performs session-end mood updates."""
    import airunner_engine.llm.mood as mood_pkg
    from airunner_engine.llm.episodic_summarizer import (
        _update_mood_if_recent,
    )

    seen: list[tuple] = []

    def _spy(sid: int, name: str, cid: int,
             chatbot_id: Any = None) -> None:
        seen.append((sid, name, cid, chatbot_id))

    monkeypatch.setattr(mood_pkg, "update_mood_from_session", _spy)
    convs = [SimpleNamespace(id=1), SimpleNamespace(id=7)]
    _update_mood_if_recent(convs, 9, "bot", 3)
    assert seen == [(9, "bot", 7, 3)]


# ── Explicit mood payload in collect ─────────────────────────

async def test_explicit_payload_beats_stale_owner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A passed payload wins over stale owner mood attrs."""
    _quiet_collect(monkeypatch)
    result = await collect_per_turn_context(
        _mood_test_owner(), LLMActionType.CHAT,
        mood_payload=dict(FRESH_MOOD),
    )
    assert "Current mood: ecstatic E" in result
    assert "stale" not in result


async def test_explicit_payload_leaves_owner_untouched(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Rendering from a payload never mutates owner state."""
    _quiet_collect(monkeypatch)
    owner = _mood_test_owner()
    await collect_per_turn_context(
        owner, LLMActionType.CHAT, mood_payload=dict(FRESH_MOOD),
    )
    assert owner._current_mood == "stale"
    assert owner._current_emoji == "S"


async def test_explicit_payload_respects_prompt_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An opted-out chatbot gets no mood block, even explicit."""
    _quiet_collect(monkeypatch)
    owner = _mood_test_owner()
    owner.chatbot.use_mood = False
    result = await collect_per_turn_context(
        owner, LLMActionType.CHAT, mood_payload=dict(FRESH_MOOD),
    )
    assert result == ""


async def test_explicit_payload_skipped_off_conversation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Non-conversational actions ignore the mood payload."""
    _quiet_collect(monkeypatch)
    result = await collect_per_turn_context(
        _mood_test_owner(), LLMActionType.GENERATE_IMAGE,
        mood_payload=dict(FRESH_MOOD),
    )
    assert result == ""


async def test_absent_payload_reads_owner_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without a payload the owner-state path is unchanged."""
    _quiet_collect(monkeypatch)
    result = await collect_per_turn_context(
        _mood_test_owner(), LLMActionType.CHAT,
    )
    assert "Current mood: stale S" in result


# ── do_generate fan-out ─────────────────────────────────────

async def _run_toggle_off(
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[list[str], FakeOwner]:
    """Run do_generate toggle-off with recording fakes."""
    events: list[str] = []
    owner = FakeOwner()

    def fake_mood(o: Any, call_chain_id: Any = None) -> dict:
        events.append("mood-start")
        time.sleep(0.05)
        events.append("mood-end")
        return dict(FRESH_MOOD)

    async def fake_setup(o: Any, *a: Any) -> str:
        events.append("setup-start")
        await asyncio.sleep(0.05)
        o._cheap_stage_hint = None
        o._workflow_manager._per_turn_context = STALE_CTX
        events.append("setup-end")
        return ""

    monkeypatch.setenv("AIRUNNER_PARALLEL_TURN", "0")
    _patch_noop_stages(monkeypatch)
    _patch_conversation(monkeypatch)
    monkeypatch.setattr(gen, "_update_and_emit_mood", fake_mood)
    monkeypatch.setattr(gen, "setup_generation_workflow", fake_setup)
    monkeypatch.setattr(gen, "run_generation_stream",
                        lambda *a: {"messages": []})
    await gen.do_generate(owner, NON_TRIVIAL, LLMActionType.CHAT)
    return events, owner


async def test_toggle_off_runs_mood_before_setup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Toggle off keeps today's strict mood-then-setup order."""
    events, owner = await _run_toggle_off(monkeypatch)
    assert events == [
        "mood-start", "mood-end", "setup-start", "setup-end",
    ]
    assert owner._current_mood == "ecstatic"
    assert owner._workflow_manager._per_turn_context == STALE_CTX


def _stale_embedded(owner: FakeOwner) -> str:
    """Embed the real stale mood block between markers."""
    stale = mood_block_for(owner, LLMActionType.CHAT)
    assert stale is not None
    return f"CTX-HEAD\n\n{stale}\n\nCTX-TAIL"


async def _run_toggle_on(
    monkeypatch: pytest.MonkeyPatch,
    delay: float,
    mood_result: Optional[dict],
) -> tuple[FakeOwner, ExitStack]:
    """Run do_generate toggle-on; caller closes the stack."""
    owner = FakeOwner()
    stack = ExitStack()

    def fake_mood(o: Any, call_chain_id: Any = None) -> Any:
        time.sleep(delay)
        return dict(mood_result) if mood_result else None

    async def fake_setup(o: Any, *a: Any) -> str:
        await asyncio.sleep(delay)
        o._cheap_stage_hint = None
        o._workflow_manager._per_turn_context = _stale_embedded(o)
        return ""

    monkeypatch.setenv("AIRUNNER_PARALLEL_TURN", "1")
    _patch_noop_stages(monkeypatch)
    _patch_conversation(monkeypatch)
    monkeypatch.setattr(gen, "_update_and_emit_mood", fake_mood)
    monkeypatch.setattr(gen, "setup_generation_workflow", fake_setup)
    monkeypatch.setattr(gen, "run_generation_stream",
                        lambda *a: {"messages": []})
    for name in _QUIET_PARTS:
        stack.enter_context(
            patch.object(per_turn_context, name, return_value=None)
        )

    async def _no_sky(o: Any, a: LLMActionType) -> tuple:
        return (None, None, None)

    stack.enter_context(
        patch.object(per_turn_context, "_gather_sky_parts",
                     new=_no_sky)
    )
    await gen.do_generate(owner, NON_TRIVIAL, LLMActionType.CHAT)
    return owner, stack


async def test_toggle_on_overlaps_mood_and_setup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Toggle on overlaps the legs and lands fresh mood."""
    delay = 0.3
    # Warm-up: first to_thread/gather/collect imports would land
    # inside the timed region when this file runs first.
    owner, stack = await _run_toggle_on(
        monkeypatch, 0.0, FRESH_MOOD,
    )
    stack.close()
    started = time.perf_counter()
    owner, stack = await _run_toggle_on(
        monkeypatch, delay, FRESH_MOOD,
    )
    elapsed = time.perf_counter() - started
    try:
        assert elapsed < 2 * delay - 0.15
        assert owner._current_mood == "ecstatic"
        stored = owner._workflow_manager._per_turn_context
        assert "Current mood: ecstatic E" in stored
        assert "Current mood: neutral" not in stored
        assert "CTX-HEAD" in stored
        assert "CTX-TAIL" in stored
    finally:
        stack.close()


async def test_toggle_on_skipped_mood_keeps_setup_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A gate-skipped gather leaves setup's context alone."""
    owner, stack = await _run_toggle_on(
        monkeypatch, 0.0, None,
    )
    try:
        assert owner._workflow_manager._per_turn_context == (
            _stale_embedded(owner)
        )
    finally:
        stack.close()


async def test_toggle_on_splice_keeps_rag_and_hint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The splice swaps only the mood block, extras untouched."""
    owner = FakeOwner()
    stack = ExitStack()

    def fake_mood(o: Any, call_chain_id: Any = None) -> dict:
        return dict(FRESH_MOOD)

    async def fake_setup(o: Any, *a: Any) -> str:
        o._cheap_stage_hint = None
        o._workflow_manager._per_turn_context = (
            _stale_embedded(o) + "\n\nRAG-BLOCK\n\nHINT-BLOCK"
        )
        return ""

    monkeypatch.setenv("AIRUNNER_PARALLEL_TURN", "1")
    _patch_noop_stages(monkeypatch)
    _patch_conversation(monkeypatch)
    monkeypatch.setattr(gen, "_update_and_emit_mood", fake_mood)
    monkeypatch.setattr(gen, "setup_generation_workflow", fake_setup)
    monkeypatch.setattr(gen, "run_generation_stream",
                        lambda *a: {"messages": []})
    for name in _QUIET_PARTS:
        stack.enter_context(
            patch.object(per_turn_context, name, return_value=None)
        )

    async def _no_sky(o: Any, a: LLMActionType) -> tuple:
        return (None, None, None)

    stack.enter_context(
        patch.object(per_turn_context, "_gather_sky_parts",
                     new=_no_sky)
    )
    try:
        await gen.do_generate(
            owner, NON_TRIVIAL, LLMActionType.CHAT,
        )
    finally:
        stack.close()
    stored = owner._workflow_manager._per_turn_context
    assert "Current mood: ecstatic E" in stored
    assert "Current mood: neutral" not in stored
    assert "RAG-BLOCK" in stored
    assert "HINT-BLOCK" in stored


def test_refresh_does_not_recollect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The refresh splices without calling collect (no re-consume)."""
    owner = FakeOwner()
    prev = mood_block_for(owner, LLMActionType.CHAT)
    assert prev is not None
    owner._workflow_manager._per_turn_context = (
        f"HEAD\n\n{prev}\n\nTAIL"
    )

    def _boom(*a: Any, **k: Any) -> Any:
        raise AssertionError("collect must not run in refresh")

    monkeypatch.setattr(
        per_turn_context, "collect_per_turn_context", _boom,
    )
    gen._refresh_per_turn_mood(
        owner, LLMActionType.CHAT, dict(FRESH_MOOD), prev,
    )
    stored = owner._workflow_manager._per_turn_context
    assert "Current mood: ecstatic E" in stored
    assert "HEAD" in stored and "TAIL" in stored


def test_refresh_missing_block_keeps_context() -> None:
    """An unfindable stale block leaves setup context alone."""
    owner = FakeOwner()
    owner._workflow_manager._per_turn_context = STALE_CTX
    gen._refresh_per_turn_mood(
        owner, LLMActionType.CHAT, dict(FRESH_MOOD),
        "never-embedded-block",
    )
    assert owner._workflow_manager._per_turn_context == STALE_CTX
