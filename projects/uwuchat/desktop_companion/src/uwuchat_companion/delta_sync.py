"""ID-based delta handling for the REST-only desktop companion.

The companion has no WebSocket; it re-polls the roster and the open
thread on a timer. These helpers decide whether a freshly fetched
payload actually differs from what is on screen (comparing record
IDs only), so unchanged polls skip UI updates instead of repainting.
Locked sessions (``{"locked": True}``) are never treated as deltas —
they pass through so the existing unlock flow takes over.
"""

from __future__ import annotations

from typing import Any

#: How often the visible roster/thread is re-polled for remote
#: changes (browser or another client). Unchanged polls are free —
#: only the ID lists are compared before any UI update.
POLL_INTERVAL_MS = 15000

_ID_KEYS = ("id", "chatbot_id", "message_id", "row_id")


def is_locked(result: Any) -> bool:
    """Return whether *result* is a locked-session marker."""
    return isinstance(result, dict) and result.get("locked") is True


def _record_id(item: Any) -> str | None:
    """Best-effort record identity for roster/thread entries."""
    if isinstance(item, dict):
        for key in _ID_KEYS:
            value = item.get(key)
            if value is not None:
                return str(value)
        return None
    return str(item)


def _entry_list(result: Any, *keys: str) -> list[Any] | None:
    """Extract the entry list from a roster/thread payload.

    Returns None for locked or unrecognised payloads (the caller
    must refetch rather than compare).
    """
    if is_locked(result) or result is None:
        return None
    if isinstance(result, list):
        return result
    if isinstance(result, dict):
        for key in keys:
            entries = result.get(key)
            if isinstance(entries, list):
                return entries
    return None


def roster_ids(result: Any) -> list[str] | None:
    """IDs on screen for a roster payload, or None when unknown."""
    entries = _entry_list(result, "characters")
    if entries is None:
        return None
    return [i for i in (_record_id(e) for e in entries) if i]


def thread_message_ids(thread: Any) -> list[str] | None:
    """Message IDs for a thread payload, or None when unknown."""
    entries = _entry_list(thread, "messages", "history")
    if entries is None:
        return None
    return [i for i in (_record_id(e) for e in entries) if i]


def roster_changed(previous: list[str] | None, result: Any) -> bool:
    """Return whether the roster payload differs from *previous*.

    Locked or unrecognised payloads always count as changed so the
    caller refetches instead of trusting a comparison it cannot make.
    """
    if previous is None or is_locked(result):
        return True
    current = roster_ids(result)
    return current is None or current != previous


def thread_changed(previous: list[str] | None, thread: Any) -> bool:
    """Return whether the thread payload differs from *previous*."""
    if previous is None or is_locked(thread):
        return True
    current = thread_message_ids(thread)
    return current is None or current != previous


def should_poll(
    current_view: str, workers_busy: bool, has_character: bool
) -> str | None:
    """Return the quiet poll action for the visible view, or None.

    *current_view* is ``"chat"``, ``"roster"``, or anything else.
    Polls are skipped while a request is in flight, on the
    login/unlock views, and for the chat view with no open thread.
    """
    if workers_busy:
        return None
    if current_view == "chat" and has_character:
        return "reload_thread"
    if current_view == "roster":
        return "characters"
    return None


__all__ = [
    "POLL_INTERVAL_MS",
    "is_locked",
    "roster_changed",
    "roster_ids",
    "should_poll",
    "thread_changed",
    "thread_message_ids",
]
