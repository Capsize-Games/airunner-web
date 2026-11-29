"""Keep only chronological, matched assistant tool-call/result pairs."""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Any

from langchain_core.messages import (
    AIMessage,
    BaseMessage,
    HumanMessage,
    ToolMessage,
)


def _call_id(call: Any) -> str | None:
    """Return a tool-call ID from a dict or LangChain call object."""
    value = (
        call.get("id")
        if isinstance(call, dict)
        else getattr(call, "id", None)
    )
    return value if isinstance(value, str) and value else None


def normalize_tool_message_pairs(
    messages: list[BaseMessage],
    logger: Any = None,
) -> list[BaseMessage]:
    """Drop orphan results and calls that do not precede a matching result."""
    pending: dict[str, deque[tuple[int, int]]] = defaultdict(deque)
    matched_calls: set[tuple[int, int]] = set()
    matched_results: set[int] = set()
    dropped_calls = dropped_results = 0
    for message_index, message in enumerate(messages):
        if isinstance(message, HumanMessage) or (
            isinstance(message, AIMessage) and not message.tool_calls
        ):
            pending.clear()
        if isinstance(message, AIMessage):
            for call_index, call in enumerate(message.tool_calls or []):
                call_id = _call_id(call)
                if call_id:
                    pending[call_id].append((message_index, call_index))
        elif isinstance(message, ToolMessage):
            call_id = getattr(message, "tool_call_id", None)
            if call_id and pending.get(call_id):
                matched_calls.add(pending[call_id].popleft())
                matched_results.add(message_index)
            else:
                dropped_results += 1

    normalized: list[BaseMessage] = []
    for message_index, message in enumerate(messages):
        if isinstance(message, ToolMessage):
            if message_index in matched_results:
                normalized.append(message)
            continue
        if isinstance(message, AIMessage) and message.tool_calls:
            kept = [
                call for call_index, call in enumerate(message.tool_calls)
                if (message_index, call_index) in matched_calls
            ]
            dropped_calls += len(message.tool_calls) - len(kept)
            if len(kept) != len(message.tool_calls):
                message = message.model_copy(update={"tool_calls": kept})
        normalized.append(message)
    if logger and (dropped_calls or dropped_results):
        logger.warning(
            "Removed unmatched tool history entries (calls=%d, results=%d)",
            dropped_calls, dropped_results,
        )
    return normalized


__all__ = ["normalize_tool_message_pairs"]
