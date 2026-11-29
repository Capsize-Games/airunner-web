"""Lost-update race: interleaved writers must not drop entries.

Incident 2026-10-05 (#310): a ``save_fact`` tool_result committed to
``conversation_events`` never reached ``conversations.value`` because
a new turn's blind full-value write overwrote the late commit. Every
persist path now reloads under the conversation's write lock before
writing, and honors ``update()``'s return value.
"""

from __future__ import annotations

import threading
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

from langchain_core.messages import ToolMessage

from airunner_engine.llm.managers.database_chat_message_history import (
    DatabaseChatMessageHistory,
)

_SESSION_CONV = (
    "airunner_engine.llm.managers.database_chat_message_history"
    "._session.Conversation"
)
_TOOL_CONV = (
    "airunner_engine.llm.managers.database_chat_message_history"
    "._tool_messages.Conversation"
)


class _BlindStore:
    """In-memory store with blind-write update semantics.

    Mirrors ``RealBaseManager``: ``get()`` returns a detached copy
    and ``update()`` overwrites the whole value, so writers racing
    without a reload lose entries.
    """

    def __init__(self) -> None:
        """Initialize one empty store."""
        self._values: dict[int, list] = {}
        self._guard = threading.Lock()

    def seed(self, conversation_id: int, value: list) -> None:
        """Set the stored value for *conversation_id*."""
        with self._guard:
            self._values[conversation_id] = list(value)

    def snapshot(self, conversation_id: int) -> list:
        """Return a copy of the stored value."""
        with self._guard:
            return list(self._values.get(conversation_id, []))

    def detached(self, conversation_id: int) -> SimpleNamespace:
        """Return a detached conversation copy, like ``get()``."""
        return SimpleNamespace(
            id=conversation_id,
            value=self.snapshot(conversation_id),
        )

    def get(self, pk: int) -> Any:
        """Return a detached copy, or None when missing."""
        with self._guard:
            if pk not in self._values:
                return None
            return SimpleNamespace(id=pk, value=list(self._values[pk]))

    def update(self, pk: int | None = None, **kwargs: Any) -> bool:
        """Blindly overwrite the stored columns; return success."""
        if pk is None or "value" not in kwargs:
            return False
        with self._guard:
            if pk not in self._values:
                return False
            self._values[pk] = list(kwargs["value"])
            return True


def _history(
    conversation_id: int,
    snapshot: SimpleNamespace,
) -> DatabaseChatMessageHistory:
    """Build a history holding *snapshot* without touching the DB."""
    history = DatabaseChatMessageHistory.__new__(
        DatabaseChatMessageHistory
    )
    history.logger = MagicMock()
    history.conversation_id = conversation_id
    history.ephemeral = False
    history.call_chain_id = None
    history._conversation = snapshot
    history._pending_tool_events = None
    history._canonical_dupe_call_ids = set()
    return history


class TestInterleavedWriters:
    """Two writers racing must both land their entries."""

    def test_stale_metadata_writers_keep_both_entries(self) -> None:
        """The incident shape: both writers loaded before either wrote.

        Without reload-before-write the second blind write drops the
        first entry; with it, both entries are present in order.
        """
        store = _BlindStore()
        store.seed(1, [])
        first = _history(1, store.detached(1))
        second = _history(1, store.detached(1))
        with patch(_SESSION_CONV, MagicMock(objects=store)):
            assert first.add_metadata_entry({"n": "a"}) is True
            assert second.add_metadata_entry({"n": "b"}) is True
        assert store.snapshot(1) == [{"n": "a"}, {"n": "b"}]

    def test_concurrent_metadata_appends_lose_nothing(self) -> None:
        """Eight threads appending at once keep every entry."""
        store = _BlindStore()
        store.seed(1, [])
        barrier = threading.Barrier(8)

        def _worker(worker_id: int) -> None:
            history = _history(1, store.detached(1))
            barrier.wait(timeout=30)
            for i in range(5):
                assert history.add_metadata_entry(
                    {"w": worker_id, "i": i}
                ) is True

        with patch(_SESSION_CONV, MagicMock(objects=store)):
            threads = [
                threading.Thread(target=_worker, args=(n,))
                for n in range(8)
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=60)
        assert not any(t.is_alive() for t in threads)
        stored = store.snapshot(1)
        assert len(stored) == 40
        assert {(e["w"], e["i"]) for e in stored} == {
            (w, i) for w in range(8) for i in range(5)
        }

    def test_tool_result_and_metadata_interleave(self) -> None:
        """Sibling persist paths share the lock, so both land."""
        store = _BlindStore()
        store.seed(1, [])
        meta_writer = _history(1, store.detached(1))
        tool_writer = _history(1, store.detached(1))
        result = ToolMessage(
            content="42", tool_call_id="call-1",
        )
        with (
            patch(_SESSION_CONV, MagicMock(objects=store)),
            patch(_TOOL_CONV, MagicMock(objects=store)),
        ):
            assert meta_writer.add_metadata_entry({"n": "m"}) is True
            tool_writer._persist_tool_result(result, "call-1")
        stored = store.snapshot(1)
        assert {"n": "m"} in stored
        assert any(
            e.get("metadata_type") == "tool_result"
            and e.get("tool_call_id") == "call-1"
            for e in stored
            if isinstance(e, dict)
        )


class TestHonoredWrites:
    """Persist failures surface instead of silently dropping data."""

    def test_failed_update_returns_false(self) -> None:
        """``update()`` False means the entry did not land."""
        objects = MagicMock()
        objects.get.return_value = SimpleNamespace(id=1, value=[])
        objects.update.return_value = False
        history = _history(
            1, SimpleNamespace(id=1, value=[{"n": "stale"}])
        )
        with patch(_SESSION_CONV, MagicMock(objects=objects)):
            assert history.add_metadata_entry({"n": "x"}) is False
        history.logger.error.assert_called()

    def test_missing_conversation_returns_false(self) -> None:
        """A conversation that will not reload cannot be appended to."""
        objects = MagicMock()
        objects.get.return_value = None
        history = _history(
            1, SimpleNamespace(id=1, value=[{"n": "stale"}])
        )
        with patch(_SESSION_CONV, MagicMock(objects=objects)):
            assert history.add_metadata_entry({"n": "x"}) is False
        objects.update.assert_not_called()
