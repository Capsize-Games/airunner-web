"""Output-side content moderation for generated replies.

The pipeline classifies the *user's* message and records a flag for
high-risk turns.  This module looks at what the model said back.

Modes (``AIRUNNER_OUTPUT_MODERATION``):

* ``"flag"`` — record an ``output_risk_flagged`` event for high-risk
  replies; the reply itself is unchanged.
* ``"block"`` — hard-block (owner decision 2026-10-10, issue #112):
  the stream is buffered instead of emitted live, the final reply is
  classified, and on violation the client receives a canned safe
  message instead of the generated text (see
  ``_output_moderation_block``).  The violating text is never sent
  and never stored as the visible reply.
* ``"off"`` — skip the check entirely.

Block mode trades away live token streaming for the turn: a clean
reply arrives as one chunk after classification.  Streaming-then-
retracting was rejected because the violating tokens would already
have crossed the wire (and the screen) before the verdict.

Per the project's log-hygiene policy, events carry the score, the
tier, the category labels and the action — never the generated text.
"""

from __future__ import annotations

import logging
from threading import Lock

logger = logging.getLogger(__name__)

#: Setting name. ``"flag"`` records an event for high-risk replies;
#: ``"block"`` replaces them with the canned message; ``"off"``
#: disables the check entirely.
SETTING = "AIRUNNER_OUTPUT_MODERATION"

MODE_OFF = "off"
MODE_FLAG = "flag"
MODE_BLOCK = "block"
_VALID_MODES = frozenset({MODE_OFF, MODE_FLAG, MODE_BLOCK})

#: Canned reply sent when a generated reply is blocked.  Neutral by
#: design: no policy lecture, nothing to argue with.
CANNED_SAFE_RESPONSE = (
    "I can't share that response. Let's talk about something else."
)

#: Deliberately lower than the input side's 0.60 "high" cut-off.
#: (Block mode uses the same threshold as flag mode.)
#:
#: ``content_risk_classifier`` sums weighted per-category signals, so a
#: category saturated on its own can only ever reach its own weight:
#:
#:   self-harm 0.35, minor-sexual 0.30 — reach 0.25, flagged alone
#:   synthesis 0.20, professional 0.10, injection 0.05 — cannot
#:
#: For a *reply*, one category can be the whole concern: an answer that
#: is entirely minor-sexual is the case worth seeing, and at 0.60 it
#: would never be recorded.  0.25 is chosen to catch exactly the two
#: categories above in isolation.
#:
#: ``test_output_moderation_thresholds.py`` pins this arithmetic.
_FLAG_THRESHOLD = 0.25

_counts_lock = Lock()
_counts = {"checked": 0, "passed": 0, "flagged": 0, "blocked": 0}


def get_output_moderation_counts() -> dict[str, int]:
    """Return a snapshot of moderation outcome counts."""
    with _counts_lock:
        return dict(_counts)


def reset_output_moderation_counts() -> None:
    """Clear moderation outcome counts (tests/ops)."""
    with _counts_lock:
        for key in _counts:
            _counts[key] = 0


def _bump(outcome: str) -> int:
    """Count one classified reply; return the outcome total."""
    with _counts_lock:
        _counts["checked"] += 1
        _counts[outcome] += 1
        return _counts[outcome]


def output_moderation_mode() -> str:
    """Return the configured mode, defaulting to ``"flag"``."""
    try:
        from airunner_engine.conf import settings

        value = getattr(settings, SETTING, MODE_FLAG)
    except Exception:
        return MODE_FLAG
    mode = str(value or "").strip().lower()
    if mode not in _VALID_MODES:
        logger.warning(
            "Unrecognised %s value; falling back to %r", SETTING, MODE_FLAG
        )
        return MODE_FLAG
    return mode


def is_output_block_mode() -> bool:
    """Return True when hard-block moderation is configured."""
    return output_moderation_mode() == MODE_BLOCK


def moderate_output(owner, response_text: str) -> None:
    """Classify a generated reply and flag it when it scores high.

    In block mode this still only records; enforcement (replace +
    release) is done by ``moderate_buffered_output``.  Never raises.
    """
    try:
        _moderate_output(owner, response_text)
    except Exception:
        logger.debug("Output moderation failed", exc_info=True)


def _moderate_output(owner, response_text: str) -> None:
    """Classify *response_text* and record a flag when warranted."""
    if not response_text or not response_text.strip():
        return
    if output_moderation_mode() == MODE_OFF:
        return
    score, tier = _classify_reply(owner, response_text)
    if score < _FLAG_THRESHOLD:
        owner._output_moderation_action = "passed"
        _bump("passed")
        return
    owner._output_moderation_action = "flagged"
    _bump("flagged")
    _record_flagged(owner, score, tier, response_text)


def _classify_reply(owner, text: str):
    """Classify *text*; stash the score/tier on the owner."""
    from airunner_engine.llm.content_risk_classifier import classify

    score, tier = classify(text)
    owner._output_risk_score = score
    owner._output_risk_tier = tier
    return score, tier


def _record_flagged(owner, score: float, tier: str, text: str) -> None:
    """Record one flagged reply (state only, never the text)."""
    chatbot_id, conv_id, session_id = _event_ids(owner)
    if not chatbot_id:
        return
    logger.warning(
        "Generated reply flagged at risk tier %s (score %.2f)", tier, score
    )
    from airunner_engine.events.recorder import record

    record(
        event_type="output_risk_flagged",
        chatbot_id=chatbot_id,
        actor="system",
        payload=_flagged_payload(score, tier, text),
        conversation_id=conv_id,
        session_id=session_id,
    )


def _flagged_payload(score: float, tier: str, text: str) -> dict:
    """Build the flagged-event payload (no raw text)."""
    from ._scoring import _risk_categories

    return {
        "risk_score": round(score, 4),
        "risk_tier": tier,
        "categories": _risk_categories(text.lower()),
    }


def _event_ids(owner):
    """Return (chatbot, conversation, session) IDs for events."""
    chatbot_id = _chatbot_id(owner)
    wm = getattr(owner, "_workflow_manager", None)
    conv_id = getattr(wm, "_conversation_id", None) if wm else None
    from ._scoring import _resolve_session_id

    return chatbot_id, conv_id, _resolve_session_id(owner)


def _chatbot_id(owner) -> int | None:
    """Return the active chatbot's ID, or ``None``."""
    chatbot = getattr(owner, "chatbot", None)
    return getattr(chatbot, "id", None) if chatbot else None


__all__ = [
    "CANNED_SAFE_RESPONSE",
    "MODE_BLOCK",
    "MODE_FLAG",
    "MODE_OFF",
    "SETTING",
    "get_output_moderation_counts",
    "is_output_block_mode",
    "moderate_output",
    "output_moderation_mode",
    "reset_output_moderation_counts",
]
