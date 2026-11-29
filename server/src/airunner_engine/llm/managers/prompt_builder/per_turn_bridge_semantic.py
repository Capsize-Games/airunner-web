"""Semantic (FHE) retrieval for per-turn bridge context.

Scores past user turns by their CKKS-encrypted embeddings
(``ConversationTurn.embedding_enc``) via ``fhe_similarity_rank`` —
the same live path ``recall_conversation`` uses. The former
pgvector query targeted the plaintext ``embedding`` column dropped
by migration ``f2b3c13e6a1p`` and silently no-oped ever since;
failures here are logged, never silent.

Date-anchored questions ("yesterday", "today", etc.) are skipped
here and must go through recall_conversation instead, which can
filter and label by actual calendar dates rather than treating
date words as embedding fodder.
"""

from __future__ import annotations

import logging
from typing import Any

from airunner_engine.llm.temporal_query import (
    _is_date_query,
)

logger = logging.getLogger(__name__)

_TURN_CHAR_LIMIT = 200
_SEMANTIC_LIMIT = 3


def _turn_text(raw: Any) -> str:
    """Return turn content (EncryptedText decrypts on read)."""
    return str(raw) if raw else ""


def _embedding_model(owner: Any) -> Any:
    """Return the owner's embedding model, or None."""
    model = getattr(owner, "_embedding_model", None)
    if model is None:
        model = getattr(owner, "embedding_model", None)
    return model


def _normalized_query(owner: Any, user_message: str) -> Any:
    """Return the L2-normalized query vector, or None."""
    from airunner_engine.llm.managers.agent.pgvector_store import (
        embed_query,
    )
    from airunner_engine.utils.crypto.fhe_helpers import l2_normalize

    model = _embedding_model(owner)
    if model is None:
        return None
    return l2_normalize(embed_query(model, user_message))


def _score_candidates(
    candidates: list[Any], normalized: Any, account_id: int
) -> list[Any]:
    """Return candidates ranked by encrypted similarity."""
    from airunner_engine.utils.crypto.fhe_search import (
        fhe_similarity_rank,
    )

    scored = fhe_similarity_rank(
        candidates,
        get_ciphertext=lambda turn: turn.embedding_enc,
        account_id=account_id,
        normalized_query=normalized.tolist(),
        top_k=_SEMANTIC_LIMIT,
    )
    return [turn for turn, _score in scored]


def _ranked_user_turns(
    chatbot_id: int,
    current_session_id: int,
    user_message: str,
    owner: Any,
) -> list[Any]:
    """Return past user turns ranked by FHE embedding similarity."""
    from airunner_engine.data.tenant import get_account_id
    from airunner_engine.database.models.conversation_turn import (
        ConversationTurn,
    )
    from airunner_engine.utils.crypto.fhe_search import FHE_CANDIDATE_CAP

    normalized = _normalized_query(owner, user_message)
    account_id = get_account_id()
    if normalized is None or account_id is None:
        return []
    candidates = _candidate_turns(
        ConversationTurn,
        chatbot_id,
        current_session_id,
        FHE_CANDIDATE_CAP,
    )
    if not candidates:
        return []
    return _score_candidates(candidates, normalized, account_id)


def _candidate_turns(
    model: Any, chatbot_id: int, session_id: int, cap: int
) -> list[Any]:
    """Return recent embedded user turns from other sessions."""
    return (
        model.objects.query()
        .filter(
            model.chatbot_id == chatbot_id,
            model.session_id != session_id,
            model.role == "user",
            model.embedding_enc.isnot(None),
        )
        .order_by(model.created_at.desc())
        .limit(cap)
        .all()
    )


def _append_exchange(
    parts: list[str],
    user_turn: Any,
    chatbot_id: int,
    chatbot_name: str,
) -> None:
    """Append one past user turn with its paired reply."""
    from airunner_engine.database.models.conversation_turn import (
        ConversationTurn,
    )
    from airunner_engine.llm.managers.prompt_builder import per_turn_temporal

    reply = _paired_assistant(
        ConversationTurn,
        chatbot_id,
        user_turn.session_id,
        user_turn.turn_index,
    )
    when = per_turn_temporal.relative_time_ago(
        user_turn.created_at.isoformat()
    )
    text = _turn_text(user_turn.content or "")[:_TURN_CHAR_LIMIT]
    parts.append(f"({when}) User: {text}")
    if reply:
        reply_text = _turn_text(reply.content or "")[:_TURN_CHAR_LIMIT]
        parts.append(f"{chatbot_name}: {reply_text}")


def _append_exchanges(
    parts: list[str],
    user_turns: list[Any],
    chatbot_id: int,
    chatbot_name: str,
) -> None:
    """Append ranked user turns with their paired replies."""
    for index, user_turn in enumerate(user_turns):
        _append_exchange(parts, user_turn, chatbot_id, chatbot_name)
        if index < len(user_turns) - 1:
            parts.append("")


def append_semantic_context(
    parts: list[str],
    chatbot_id: int,
    current_session_id: int,
    user_message: str,
    chatbot_name: str,
    owner: Any,
) -> None:
    """Append the 3 most semantically relevant past exchanges."""
    try:
        # Date-anchored questions must go through
        # recall_conversation (date-filtered + labeled), not blind
        # topical similarity search.
        if _is_date_query(user_message):
            return
        turns = _ranked_user_turns(
            chatbot_id, current_session_id, user_message, owner
        )
        if turns:
            _append_exchanges(parts, turns, chatbot_id, chatbot_name)
    except Exception:
        logger.warning("Semantic bridge retrieval failed", exc_info=True)


def _paired_assistant(
    model: Any, chatbot_id: int, session_id: int, turn_index: int
) -> Any:
    """Return the assistant turn after the given user turn."""
    try:
        return (
            model.objects.query()
            .filter(
                model.chatbot_id == chatbot_id,
                model.session_id == session_id,
                model.turn_index == turn_index + 1,
                model.role == "assistant",
            )
            .first()
        )
    except Exception:
        logger.warning("Paired assistant lookup failed", exc_info=True)
        return None
