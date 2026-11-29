"""Tests for the per-turn semantic bridge FHE re-point.

Regression coverage for the dead query that targeted the dropped
plaintext ``ConversationTurn.embedding`` pgvector column: the
bridge must rank past turns through the live FHE
``embedding_enc`` path (as ``recall_conversation`` does), so these
tests fail against any bridge that queries the dropped column.
"""

from __future__ import annotations

import datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import pytest

from airunner_engine.database.models.conversation_turn import (
    ConversationTurn,
)
from airunner_engine.llm.managers.prompt_builder import (
    per_turn_bridge_semantic as bridge,
)

_TENANT = "airunner_engine.data.tenant.get_account_id"
_STORE = "airunner_engine.llm.managers.agent.pgvector_store"
_SEARCH = "airunner_engine.utils.crypto.fhe_search"


class _FakeQuery:
    """Chainable query double recording every filter clause."""

    def __init__(self, rows: list[Any], first_row: Any) -> None:
        self._rows = rows
        self._first_row = first_row
        self.filters: list[str] = []

    def filter(self, *clauses: Any) -> _FakeQuery:
        """Record filter clauses and stay chainable."""
        self.filters.extend(str(clause) for clause in clauses)
        return self

    def order_by(self, *_args: Any) -> _FakeQuery:
        """Stay chainable."""
        return self

    def limit(self, _count: int) -> _FakeQuery:
        """Stay chainable."""
        return self

    def all(self) -> list[Any]:
        """Return the preset candidate rows."""
        return self._rows

    def first(self) -> Any:
        """Return the preset paired-assistant row."""
        return self._first_row


class _FakeManager:
    """Objects-manager double handing out one recording query."""

    def __init__(self, query: _FakeQuery) -> None:
        self._query = query

    def query(self, *_args: Any) -> _FakeQuery:
        """Return the recording query."""
        return self._query


def _turn(content: str, role: str, index: int) -> SimpleNamespace:
    """Build one fake conversation turn row."""
    return SimpleNamespace(
        content=content,
        role=role,
        session_id=7,
        turn_index=index,
        embedding_enc=b"ciphertext",
        created_at=datetime.datetime(2026, 10, 30, 12, 0, 0),
    )


@pytest.fixture()
def fake_query(monkeypatch: pytest.MonkeyPatch) -> _FakeQuery:
    """Install the recording manager on ConversationTurn."""
    query = _FakeQuery(
        rows=[_turn("I planted tomatoes", "user", 0)],
        first_row=_turn("Tomatoes need sun", "assistant", 1),
    )
    monkeypatch.setattr(ConversationTurn, "_objects", _FakeManager(query))
    return query


def _run_bridge() -> list[str]:
    """Run the bridge with FHE/embedder/account doubles."""
    parts: list[str] = []
    owner = SimpleNamespace(_embedding_model=object())
    with (
        patch(f"{_STORE}.embed_query", return_value=[1.0, 0.0]),
        patch(_TENANT, return_value=42),
        patch(
            f"{_SEARCH}.fhe_similarity_rank",
            side_effect=_fake_rank,
        ) as rank,
    ):
        bridge.append_semantic_context(
            parts, 3, 9, "how are my tomatoes doing", "Sub", owner
        )
    assert rank.call_count == 1
    return parts


def _fake_rank(candidates: list, **kwargs: Any) -> list:
    """Assert ciphertext extraction; return top candidate scored."""
    assert kwargs["account_id"] == 42
    assert kwargs["top_k"] == 3
    ciphertext = kwargs["get_ciphertext"](candidates[0])
    assert ciphertext == b"ciphertext"
    return [(candidates[0], 0.9)]


class TestSemanticBridgeFhe:
    """The bridge ranks via embedding_enc, never the dropped column."""

    def test_model_has_only_encrypted_embedding(self) -> None:
        """The dropped plaintext column stays gone (f2b3c13e6a1p)."""
        assert not hasattr(ConversationTurn, "embedding")
        assert hasattr(ConversationTurn, "embedding_enc")

    def test_bridge_appends_ranked_exchange(
        self, fake_query: _FakeQuery
    ) -> None:
        """Ranked past exchange reaches the prompt parts."""
        parts = _run_bridge()
        joined = "\n".join(parts)
        assert "I planted tomatoes" in joined
        assert "Sub: Tomatoes need sun" in joined

    def test_bridge_filters_on_embedding_enc(
        self, fake_query: _FakeQuery
    ) -> None:
        """Candidate query filters the encrypted column only."""
        _run_bridge()
        clauses = " ".join(fake_query.filters)
        assert "conversation_turns.embedding_enc" in clauses
        assert "conversation_turns.embedding " not in clauses
        assert "conversation_turns.embedding)" not in clauses

    def test_date_query_skips_semantic_search(
        self, fake_query: _FakeQuery
    ) -> None:
        """Date-anchored questions never reach the ranker."""
        parts: list[str] = []
        owner = SimpleNamespace(_embedding_model=object())
        with patch(f"{_SEARCH}.fhe_similarity_rank") as rank:
            bridge.append_semantic_context(
                parts,
                3,
                9,
                "what did we say yesterday",
                "Sub",
                owner,
            )
        assert parts == []
        rank.assert_not_called()
