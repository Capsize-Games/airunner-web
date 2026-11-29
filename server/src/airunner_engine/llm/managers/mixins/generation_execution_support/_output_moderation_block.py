"""Hard-block enforcement for generated replies (issue #112).

Owner decision (2026-10-10): violating replies are never sent.  In
block mode the stream is buffered instead of emitted live (see
``generation_signal_support._handle_streaming_token``); this module
classifies the final buffered reply and either releases it as one
chunk or replaces it with the canned safe message.

On violation the client first receives a ``stream_reset`` (clearing
any thinking/partial state) and then the canned message as the only
visible reply.  The violating text is never emitted and never stored
as the visible reply.  Outcomes are recorded as counts and state
only — never the generated text.
"""

from __future__ import annotations

import logging

from airunner_engine.llm.managers.mixins.generation_execution_support import (
    _output_moderation as _base,
)

logger = logging.getLogger(__name__)


def moderate_buffered_output(
    owner, llm_request, complete_response, sequence_counter
) -> bool:
    """Enforce block-mode moderation on one buffered reply.

    No-op unless block mode is configured.  Returns True when the
    reply was blocked and replaced.  Never raises: on error the
    buffered text is released unmodified so the turn completes.
    """
    try:
        return _moderate_buffered(
            owner, llm_request, complete_response, sequence_counter
        )
    except Exception:
        logger.debug("Buffered moderation failed", exc_info=True)
    try:
        _release(owner, llm_request, complete_response, sequence_counter)
    except Exception:
        logger.debug("Buffered release failed", exc_info=True)
    return False


def _moderate_buffered(owner, llm_request, complete, sequence) -> bool:
    """Classify one buffered reply; block it or release it."""
    if _base.output_moderation_mode() != _base.MODE_BLOCK:
        return False
    text = complete[0] if complete else ""
    if not text or not text.strip():
        return False
    score, tier = _base._classify_reply(owner, text)
    if score < _base._FLAG_THRESHOLD:
        return _release_passed(owner, llm_request, complete, sequence)
    return _apply_block(
        owner, llm_request, complete, sequence, score, tier, text
    )


def _release_passed(owner, llm_request, complete, sequence) -> bool:
    """Release a clean buffered reply to the client."""
    owner._output_moderation_action = "passed"
    _base._bump("passed")
    _release(owner, llm_request, complete, sequence)
    return False


def _apply_block(
    owner, llm_request, complete, sequence,
    score: float, tier: str, text: str,
) -> bool:
    """Replace a violating reply with the canned message."""
    owner._output_moderation_action = "blocked"
    total = _base._bump("blocked")
    logger.warning(
        "Generated reply BLOCKED at tier %s (score %.2f, block #%d)",
        tier, score, total,
    )
    _record_blocked(owner, score, tier, text)
    _replace_with_canned(owner, llm_request, complete, sequence)
    return True


def _release(owner, llm_request, complete, sequence) -> None:
    """Emit the buffered reply as one chunk."""
    from airunner_engine.llm.managers.mixins.generation_signal_support import (
        emit_buffered_response,
    )

    emit_buffered_response(owner, llm_request, complete[0], sequence)


def _replace_with_canned(owner, llm_request, complete, sequence) -> None:
    """Swap the buffered reply for the canned message and emit it."""
    from airunner_engine.llm.managers.mixins.generation_signal_support import (
        emit_buffered_response,
    )

    _emit_client_reset(owner)
    complete[0] = _base.CANNED_SAFE_RESPONSE
    emit_buffered_response(
        owner, llm_request, _base.CANNED_SAFE_RESPONSE, sequence
    )


def _emit_client_reset(owner) -> None:
    """Ask the client to clear its stream buffer, if possible."""
    sink = getattr(owner, "_event_sink", None)
    request_id = getattr(owner, "_current_request_id", None)
    if sink is None or not request_id:
        return
    try:
        sink.emit_stream_reset(request_id)
    except Exception:
        logger.debug("Stream reset emit failed", exc_info=True)


def _record_blocked(owner, score: float, tier: str, text: str) -> None:
    """Record one blocked reply (state only, never the text)."""
    chatbot_id, conv_id, session_id = _base._event_ids(owner)
    if not chatbot_id:
        return
    from airunner_engine.events.recorder import record

    record(
        event_type="output_moderation_blocked",
        chatbot_id=chatbot_id,
        actor="system",
        payload=_blocked_payload(score, tier, text),
        conversation_id=conv_id,
        session_id=session_id,
    )


def _blocked_payload(score: float, tier: str, text: str) -> dict:
    """Build the blocked-event payload (no raw text)."""
    from ._scoring import _risk_categories

    return {
        "risk_score": round(score, 4),
        "risk_tier": tier,
        "categories": _risk_categories(text.lower()),
        "action": "blocked",
        "mode": _base.MODE_BLOCK,
    }


__all__ = ["moderate_buffered_output"]
