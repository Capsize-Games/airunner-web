"""Per-conversation write locks for ``conversations.value`` updates.

``Conversation.value`` is a single encrypted JSON column, so every
append is a read-modify-write of the whole list: the caller reads the
current value, appends an entry, and writes the full list back. Two
writers that interleave those steps (a slow tool result landing after
a turn boundary, two concurrent image generations) silently lose one
entry — the last write wins.

All ``value`` writers must hold :func:`conversation_write_lock` across
their reload and their write so the read-modify-write is atomic within
this process. The stripes are fixed-size so the registry cannot grow
without bound on a long-lived server; unrelated conversations may
share a stripe, which only costs a little extra serialization.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager

_NUM_STRIPES = 64
_STRIPES: list[threading.Lock] = [
    threading.Lock() for _ in range(_NUM_STRIPES)
]


@contextmanager
def conversation_write_lock(
    conversation_id: int | None,
) -> Iterator[None]:
    """Serialize read-modify-write cycles for one conversation."""
    stripe = _STRIPES[hash(conversation_id) % _NUM_STRIPES]
    with stripe:
        yield


__all__ = ["conversation_write_lock"]
