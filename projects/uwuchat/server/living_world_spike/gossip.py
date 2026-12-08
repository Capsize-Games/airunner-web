"""Gossip Rule retrieval filter (issue #26 spike, throwaway).

Implements the blueprint rule from
``wiki/UwUChat-Living-World-Architecture.md`` §2: before any
knowledge retrieval, check the active conversation's participant
list and return only chunks whose ``visible_to`` set is a subset
of the current participants. Enforcement is structural metadata,
never content inspection. Unknown or missing visibility fails
closed (chunk is withheld).
"""

from __future__ import annotations

from typing import NamedTuple


class KnowledgeChunk(NamedTuple):
    """One retrievable knowledge unit with structural visibility."""

    text: str
    visible_to: frozenset[int] | None
    source: str


def _is_visible(chunk: KnowledgeChunk, participants: frozenset[int]) -> bool:
    """Return True only when the chunk's visibility is known."""
    if not isinstance(chunk.visible_to, frozenset):
        return False
    if len(chunk.visible_to) == 0:
        return False
    return chunk.visible_to <= participants


def filter_visible(
    chunks: list[KnowledgeChunk],
    participants: list[int] | tuple[int, ...] | set[int],
) -> list[KnowledgeChunk]:
    """Return the chunks visible to exactly these participants."""
    allowed = frozenset(participants)
    return [c for c in chunks if _is_visible(c, allowed)]
