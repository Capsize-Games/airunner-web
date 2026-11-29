"""Generation entry point and model-usage event emission.

Extracted from ``generation_execution_support``.  ``do_generate`` is
the main entry point that orchestrates scoring, tier swapping, mood,
workflow setup, streaming, finalization, and summarization.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Dict, Optional

from airunner_engine.contract_enums import LLMActionType
from airunner_engine.llm.parallel_turn import is_parallel_turn_enabled
from airunner_engine.llm.fast_lane import (
    clear_fast_lane,
    is_trivial_turn,
    mark_fast_lane,
)
from airunner_engine.llm.llm_request import LLMRequest
from airunner_engine.llm.pipeline_loader import pipeline_config
from airunner_engine.llm.managers.mixins.conversation_summarization import (
    maybe_summarize_checkpoint,
)
from airunner_engine.llm.session_manager import touch_session_last_message_at
from airunner_engine.llm.managers.mixins.generation_execution_finalize import (
    finalize_generation,
)
from airunner_engine.llm.managers.mixins.generation_model_support import (
    ensure_workflow_manager_ready,
    invalid_model_path_response,
)
from airunner_engine.llm.managers.mixins.generation_stream_support import (
    executed_tools_from_workflow,
)
from airunner_engine.llm.managers.mixins.generation_workflow_support import (
    setup_generation_workflow,
)
from airunner_engine.llm.managers.mixins.generation_execution_support._mood import (
    _emit_mood_to_client,
    _persist_auto_mood,
    _update_and_emit_mood,
)
from airunner_engine.llm.managers.mixins.generation_execution_support._scheduling import (
    _log_deep_research_action,
    _maybe_schedule_curiosity,
    _maybe_schedule_extraction,
    _resolve_conversation_id,
    _schedule_mid_session_tasks,
)
from ._output_moderation import (
    is_output_block_mode,
    moderate_output,
)
from ._output_moderation_block import moderate_buffered_output
from airunner_engine.llm.managers.mixins.generation_execution_support._scoring import (
    _compute_turn_scores,
)
from airunner_engine.llm.managers.mixins.generation_execution_support._streaming import (
    run_generation_stream,
)
from airunner_engine.llm.managers.mixins.generation_execution_support._tier import (
    _apply_dialogue_tier_model,
    _restore_dialogue_model,
)


async def do_generate(
    owner,
    prompt: str,
    action: LLMActionType,
    system_prompt: Optional[str] = None,
    llm_request: Optional[Any] = None,
    do_tts_reply: bool = True,
    extra_context: Optional[Dict[str, Dict[str, Any]]] = None,
    skip_tool_setup: bool = False,
) -> Dict[str, Any]:
    """Generate a response using the loaded LLM."""
    del do_tts_reply, extra_context
    _phase_start = time.perf_counter()
    _phase_ms: dict[str, float] = {}

    def _end_phase(name: str) -> None:
        nonlocal _phase_start
        now = time.perf_counter()
        _phase_ms[name] = round((now - _phase_start) * 1000.0, 1)
        _phase_start = now

    try:
        from airunner_engine.llm.tools.knowledge_tools.record import (
            clear_turn_cache,
        )
        clear_turn_cache()
    except Exception:
        pass
    invalid_path = invalid_model_path_response(owner)
    if invalid_path:
        return invalid_path
    _end_phase("preflight")
    # Fast-lane gate (plan §3b): recomputed here so direct
    # do_generate callers get the same skips, and so the owner mark
    # is always fresh for per-turn-context consumers below.
    fast_lane_trivial = is_trivial_turn(prompt, owner)
    if fast_lane_trivial:
        mark_fast_lane(owner)
    else:
        clear_fast_lane(owner)
    _compute_turn_scores(owner, prompt)
    _end_phase("scores")
    if fast_lane_trivial:
        # Fast lane: keep the computed scores, but pin the cheapest
        # tier instead of the scored one.
        owner._complexity_tier = _minimal_tier_name()
    _apply_dialogue_tier_model(owner)
    _log_deep_research_action(owner, action)
    _end_phase("tier")
    # Hoisted ahead of the mood branch: the parallel path runs
    # setup inside the mood gather, so both must be ready first.
    # Pure assignments — the sequential path is unaffected.
    llm_request = llm_request or LLMRequest()
    owner._current_prompt = prompt
    parallel_turn = not fast_lane_trivial and is_parallel_turn_enabled()
    # Compute fresh mood BEFORE building the prompt so the LLM receives
    # an up-to-date emotional state in its per-turn context.
    prev_mood_block: Optional[str] = None
    if fast_lane_trivial:
        # Fast lane: reuse the persisted mood instead of
        # recomputing it (which costs an LLM call on interval
        # turns).
        mood_payload = _persisted_mood_payload(owner)
    elif parallel_turn:
        # Snapshot the exact block the setup leg is about to
        # embed, so the refresh can splice-replace just it.
        prev_mood_block = _snapshot_mood_block(owner, action)
        mood_payload = await _gather_mood_and_setup(
            owner,
            getattr(owner, "_call_chain_id", None),
            action,
            system_prompt,
            skip_tool_setup,
            llm_request,
        )
    else:
        mood_payload = _update_and_emit_mood(
            owner, getattr(owner, "_call_chain_id", None)
        )
    if mood_payload:
        owner._current_mood = mood_payload.get("mood", "neutral")
        owner._current_emoji = mood_payload.get("emoji", "😐")
        owner._current_kaomoji = mood_payload.get(
            "kaomoji", "(｡◕ᴗ◕｡)"
        )
        _emit_mood_to_client(owner, mood_payload)
        # Persist auto-mood to conv.user_data so the kaomoji survives
        # browser reload.  The _attach_mood path only fires when
        # update_mood runs as a tool; the auto-mood computed here
        # by intra-session logic must be persisted independently.
        _persist_auto_mood(owner, mood_payload)
        # Stash mood for add_message() to attach directly to this turn's
        # assistant message (set here, before run_generation_stream()
        # triggers the checkpoint write that persists it) — same pattern
        # as _pending_call_chain_id above. update_mood may override this
        # with a more specific self-report later in the same turn via
        # _maybe_restore_mood_state().
        _memory = getattr(owner, "_memory", None)
        if _memory:
            msg_hist = getattr(_memory, "message_history", None)
            if msg_hist is not None:
                msg_hist._pending_bot_mood = mood_payload
    if fast_lane_trivial:
        owner.logger.info(
            "[FAST LANE] trivial turn — tier pinned to %s, mood %s",
            owner._complexity_tier,
            "reused from conversation"
            if mood_payload
            else "unavailable, continuing without",
        )
    _end_phase("mood")
    if parallel_turn:
        # Setup already ran inside the gather; splice the fresh
        # mood block over the snapshotted one so this turn sees
        # the new mood without re-collecting (plan §3c F3).
        _refresh_per_turn_mood(
            owner, action, mood_payload, prev_mood_block
        )
    else:
        await setup_generation_workflow(
            owner, action, system_prompt, skip_tool_setup,
            llm_request,
        )
    _end_phase("setup")
    complete_response = [""]
    sequence_counter = [0]
    owner._interrupted = False
    owner._turn_failed = False
    workflow_error = ensure_workflow_manager_ready(owner)
    if workflow_error:
        return workflow_error
    _end_phase("ready")
    result = run_generation_stream(
        owner, prompt, llm_request, complete_response, sequence_counter
    )
    _end_phase("stream")
    _log = getattr(owner, "logger", None)
    if _log is not None:
        _log.info(
            "[PROFILE turn] %s",
            " ".join(
                f"{key}={val}ms" for key, val in _phase_ms.items()
            ),
        )
    _record_model_used_event(owner)
    if is_output_block_mode():
        moderate_buffered_output(
            owner, llm_request, complete_response, sequence_counter
        )
    else:
        moderate_output(owner, complete_response[0])
    _maybe_schedule_extraction(owner, prompt, complete_response[0])
    _maybe_schedule_curiosity(owner, prompt, complete_response[0], action)
    _schedule_mid_session_tasks(owner)
    wm = getattr(owner, "_workflow_manager", None)
    touch_session_last_message_at(
        getattr(wm, "_conversation_id", None) if wm else None
    )
    # Finalize the visible response BEFORE summarization so the user's
    # reply is safely extracted from the materialized result dict
    # before checkpoint rewriting could affect it.  Summarization
    # rewrites the LangGraph checkpoint state (reassigns
    # state["messages"]), and while result["messages"] is a captured
    # Python list, defensive ordering avoids any subtle interaction
    # between summarization and response finalization.
    if not getattr(owner, "_turn_failed", False):
        executed_tools = executed_tools_from_workflow(
            owner._workflow_manager
        )
        final = finalize_generation(
            owner,
            llm_request,
            result,
            complete_response,
            sequence_counter,
            executed_tools,
            prompt,
        )
        # Push the fresh mood to the client so the kaomoji display updates.
        _emit_mood_to_client(owner, mood_payload)
        from airunner_engine.llm.interjection_engine import (
            maybe_schedule_interjection,
        )
        maybe_schedule_interjection(
            owner, prompt, complete_response[0], action
        )
    else:
        final = {"response": complete_response[0], "tools": []}
    # Run summarization AFTER the turn's response has been finalized
    # so it cannot affect what the user sees.  Summarization is a
    # background maintenance task and should never race with the
    # extraction of this turn's reply from the checkpoint.
    maybe_summarize_checkpoint(owner)
    _restore_dialogue_model(owner)
    return final


async def _gather_mood_and_setup(
    owner: Any,
    call_chain_id: Optional[str],
    action: LLMActionType,
    system_prompt: Optional[str],
    skip_tool_setup: bool,
    llm_request: Any,
) -> Optional[Dict[str, Any]]:
    """Overlap mood recompute with workflow setup (plan §3c F3).

    The sync mood path runs in a worker thread; its result
    crosses back via the return value only (plan §6.2).
    """
    mood_payload, _ = await asyncio.gather(
        asyncio.to_thread(_update_and_emit_mood, owner, call_chain_id),
        setup_generation_workflow(
            owner, action, system_prompt, skip_tool_setup,
            llm_request,
        ),
    )
    return mood_payload


def _snapshot_mood_block(
    owner: Any, action: LLMActionType
) -> Optional[str]:
    """Render the mood block the setup leg is about to embed."""
    from airunner_engine.llm.managers.prompt_builder.per_turn_context import (
        mood_block_for,
    )

    try:
        return mood_block_for(owner, action)
    except Exception:
        return None


def _refresh_per_turn_mood(
    owner: Any,
    action: LLMActionType,
    mood_payload: Optional[Dict[str, Any]],
    prev_block: Optional[str],
) -> None:
    """Splice the gathered mood block over the snapshotted one.

    Re-collecting here would re-consume the curiosity question
    and repeat bridge retrieval; a single exact replacement keeps
    every other part (RAG, hints, fetches) untouched.  When the
    old block cannot be found, the setup context stands.
    """
    if not mood_payload or not prev_block:
        return
    wm = getattr(owner, "_workflow_manager", None)
    if wm is None:
        return
    current = getattr(wm, "_per_turn_context", "") or ""
    if prev_block not in current:
        owner.logger.warning(
            "[F3] Stale mood block not found; keeping setup context"
        )
        return
    from airunner_engine.llm.managers.prompt_builder.per_turn_context import (
        mood_block_for,
    )

    new_block = mood_block_for(owner, action, mood_payload)
    if not new_block:
        return
    wm._per_turn_context = current.replace(prev_block, new_block, 1)


def _minimal_tier_name() -> str:
    """Return the first (cheapest) DIALOGUE tier name."""
    try:
        tiers = pipeline_config("DIALOGUE").get("tiers", [])
        if tiers and isinstance(tiers, list):
            first = tiers[0]
            if isinstance(first, dict) and first.get("name"):
                return str(first["name"])
    except Exception:
        pass
    return "minimal"


def _persisted_mood_payload(owner) -> Optional[dict]:
    """Return the persisted ``conv.user_data`` mood payload, if any.

    Fast-lane reuse path: no LLM call, no interval gating.
    """
    try:
        stored = _stored_conversation_mood(owner)
        if stored is None:
            return None
        return {
            "mood": stored.get("mood", "neutral"),
            "emoji": stored.get("emoji", "😐"),
            "kaomoji": stored.get("kaomoji", "(｡◕ᴗ◕｡)"),
        }
    except Exception:
        return None


def _stored_conversation_mood(owner) -> Optional[dict]:
    """Return the raw stored ``current_mood`` dict, or None."""
    conv_id = _resolve_conversation_id(owner)
    if conv_id is None:
        return None
    from airunner_engine.database.models.conversation import (
        Conversation,
    )

    conv = Conversation.objects.get(conv_id)
    stored = (getattr(conv, "user_data", None) or {}).get(
        "current_mood"
    )
    return stored if isinstance(stored, dict) else None


def _record_model_used_event(owner) -> None:
    """Emit a model_used ConversationEvent for the final response model."""
    try:
        wm = getattr(owner, "_workflow_manager", None)
        if wm is None:
            return
        model_info = getattr(wm, "_current_model_info", None)
        if not model_info:
            return
        chatbot = getattr(wm, "chatbot", None)
        chatbot_id = getattr(chatbot, "id", None) if chatbot else None
        if not chatbot_id:
            return
        from airunner_engine.events.recorder import record

        memory = getattr(owner, "_memory", None)
        msg_hist = getattr(memory, "message_history", None) if memory else None
        conversation_id = None
        session_id = None
        if msg_hist is not None:
            conv = getattr(msg_hist, "_conversation", None)
            if conv is not None:
                conversation_id = getattr(conv, "id", None)
                session_id = getattr(conv, "session_id", None)
        record(
            "model_used",
            chatbot_id=chatbot_id,
            actor="assistant",
            payload={
                "pipeline_key": model_info.get("pipeline_key", ""),
                "model_id": model_info.get("model_id", ""),
                "provider": model_info.get("provider", ""),
            },
            conversation_id=conversation_id,
            session_id=session_id,
        )
    except Exception:
        pass
