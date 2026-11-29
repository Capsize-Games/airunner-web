"""Tool-call/result pairing integrity in chat history.

Providers reject a request whose ``tool`` message has no matching
assistant ``tool_calls`` entry ("No function call found for function
call output"). Two guards keep history pairable:

1. Write side: a repeat call with identical name+args is deduplicated
   by canonical identity — its result must be skipped too, otherwise
   the result persists without its call (orphan).
2. Read side: pre-existing orphan results (persisted before the write
   fix) are dropped when history is reconstructed for the model.
3. Read side: orphan calls (whose result never reached storage, e.g.
   the 2026-10-05 Meta 400 for chatcmpl-tool-9b73faeaaf15a8aa) are
   stripped from the assistant message so the request stays valid.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    ToolMessage,
)

from airunner_engine.llm.managers.database_chat_message_history import (
    DatabaseChatMessageHistory,
)


class _FakeLogger:
    """No-op logger stub for history tests."""

    def debug(self, *args: Any, **kwargs: Any) -> None:
        """No-op debug log."""

    def info(self, *args: Any, **kwargs: Any) -> None:
        """No-op info log."""

    def warning(self, *args: Any, **kwargs: Any) -> None:
        """No-op warning log."""

    def error(self, *args: Any, **kwargs: Any) -> None:
        """No-op error log."""

    def exception(self, *args: Any, **kwargs: Any) -> None:
        """No-op exception log."""


def _history_with_value(
    value: list[dict],
) -> DatabaseChatMessageHistory:
    """Build a history instance over an in-memory value list."""
    history = DatabaseChatMessageHistory.__new__(
        DatabaseChatMessageHistory
    )
    history.logger = _FakeLogger()  # type: ignore[assignment]
    history.conversation_id = 1
    history.ephemeral = False
    history.call_chain_id = None
    history._conversation = SimpleNamespace(value=value, id=1)
    history._pending_tool_events = None
    history._load_conversation = lambda: None  # type: ignore[method-assign]
    return history


@contextmanager
def _patched_conversation(
    history: DatabaseChatMessageHistory,
) -> Iterator[None]:
    """Route Conversation.objects calls to the fake conversation."""
    fake_objects = MagicMock()
    fake_objects.get.return_value = history._conversation
    with (
        patch(
            "airunner_engine.llm.managers.database_chat_message_history"
            "._tool_messages.Conversation"
        ) as mock_tm,
        patch(
            "airunner_engine.llm.managers.database_chat_message_history"
            "._base.Conversation"
        ) as mock_base,
    ):
        mock_tm.objects = fake_objects
        mock_base.objects = fake_objects
        yield


def _tool_ids(messages: list[BaseMessage]) -> set[str]:
    """Collect assistant tool-call IDs from reconstructed messages."""
    known: set[str] = set()
    for message in messages:
        if isinstance(message, AIMessage) and message.tool_calls:
            for call in message.tool_calls:
                call_id = call.get("id") if isinstance(call, dict) else None
                if call_id:
                    known.add(call_id)
    return known


def _result_ids(messages: list[BaseMessage]) -> set[str]:
    """Collect tool-result IDs from reconstructed messages."""
    return {
        message.tool_call_id
        for message in messages
        if isinstance(message, ToolMessage)
    }


def _ai_call(call_id: str) -> AIMessage:
    """Build an assistant message calling get_time with *call_id*."""
    return AIMessage(
        content="",
        tool_calls=[{"name": "get_time", "args": {}, "id": call_id}],
    )


# Real tool-call ID shapes from the 2026-10-05 incident
# (conversation_events for tenant_8e2ce7223d974649bef4d34db6980888).
_INCIDENT_CALL_ID = "chatcmpl-tool-9b73faeaaf15a8aa"
_MATCHED_CALL_ID = "chatcmpl-tool-a42d0e301607a437"
_POISONED_RESULT_ID = "call_01a10890ce377561b096feb5ff517fa6"


def _calls_entry(call_ids: list[str]) -> dict:
    """Build a tool_calls storage entry for *call_ids*."""
    return {
        "role": "tool_calls",
        "metadata_type": "tool_calls",
        "content": "Tool calls",
        "tool_calls": [
            {"name": "save_fact", "args": {}, "id": call_id}
            for call_id in call_ids
        ],
    }


def _result_entry(call_id: str) -> dict:
    """Build a tool_result storage entry for *call_id*."""
    return {
        "role": "tool_result",
        "metadata_type": "tool_result",
        "content": "ok",
        "tool_call_id": call_id,
    }


def _kept_call_ids(messages: list[BaseMessage]) -> list[str]:
    """Collect kept assistant tool-call IDs in message order."""
    kept: list[str] = []
    for message in messages:
        if isinstance(message, AIMessage) and message.tool_calls:
            for call in message.tool_calls:
                call_id = call.get("id") if isinstance(call, dict) else None
                if call_id:
                    kept.append(call_id)
    return kept


def test_repeat_call_result_stays_paired() -> None:
    """A canonical-duplicate call must not orphan its persisted result."""
    history = _history_with_value([])
    with _patched_conversation(history):
        history.add_message(_ai_call("call-A"))
        history.add_message(
            ToolMessage(content="noon", tool_call_id="call-A")
        )
        history.add_message(_ai_call("call-B"))
        history.add_message(
            ToolMessage(content="noon", tool_call_id="call-B")
        )
        messages = history.messages
    assert _result_ids(messages) <= _tool_ids(messages)
    assert "call-B" not in _result_ids(messages)
    assert _tool_ids(messages) == {"call-A"}


def test_read_path_drops_preexisting_orphan() -> None:
    """Orphan results already in storage are dropped on reconstruction."""
    value = [
        {
            "role": "tool_calls",
            "metadata_type": "tool_calls",
            "content": "Tool calls",
            "tool_calls": [
                {"name": "get_time", "args": {}, "id": "call-A"}
            ],
        },
        {
            "role": "tool_result",
            "metadata_type": "tool_result",
            "content": "noon",
            "tool_call_id": "call-A",
        },
        {
            "role": "tool_result",
            "metadata_type": "tool_result",
            "content": "noon",
            "tool_call_id": "call-orphan",
        },
    ]
    history = _history_with_value(value)
    with _patched_conversation(history):
        messages = history.messages
    assert _result_ids(messages) == {"call-A"}
    assert _tool_ids(messages) == {"call-A"}


def test_read_path_strips_orphan_call() -> None:
    """An assistant call with no stored result is stripped on read."""
    value = [_calls_entry([_INCIDENT_CALL_ID])]
    history = _history_with_value(value)
    with _patched_conversation(history):
        messages = history.messages
    assert _kept_call_ids(messages) == []
    assert _tool_ids(messages) <= _result_ids(messages)


def test_read_path_keeps_matched_call() -> None:
    """A paired call survives while an unrelated orphan result drops."""
    value = [
        _calls_entry([_INCIDENT_CALL_ID]),
        _result_entry(_INCIDENT_CALL_ID),
        _result_entry(_POISONED_RESULT_ID),
    ]
    history = _history_with_value(value)
    with _patched_conversation(history):
        messages = history.messages
    assert _kept_call_ids(messages) == [_INCIDENT_CALL_ID]
    assert _result_ids(messages) == {_INCIDENT_CALL_ID}


def test_read_path_strips_only_orphaned_in_batch() -> None:
    """A batched entry keeps matched calls and strips orphaned ones."""
    value = [
        _calls_entry([_MATCHED_CALL_ID, _INCIDENT_CALL_ID]),
        _result_entry(_MATCHED_CALL_ID),
    ]
    history = _history_with_value(value)
    with _patched_conversation(history):
        messages = history.messages
    assert _kept_call_ids(messages) == [_MATCHED_CALL_ID]
    assert _tool_ids(messages) <= _result_ids(messages)
