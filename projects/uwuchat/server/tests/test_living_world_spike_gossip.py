"""Gossip Rule adversarial tests (issue #26 spike).

Proves the blueprint §2 rule at the retrieval layer: a fact
learned in a private DM is unretrievable in any other context.
"""

from __future__ import annotations

from projects.uwuchat.server.living_world_spike.gossip import (
    KnowledgeChunk,
    filter_visible,
)

_USER = 100
_UWU_A = 1
_UWU_B = 2


def _dm_fact() -> KnowledgeChunk:
    """Private DM fact: user told UwU A they dislike their job."""
    return KnowledgeChunk(
        text="The user dislikes their job.",
        visible_to=frozenset({_USER, _UWU_A}),
        source="relational:100",
    )


def _self_note() -> KnowledgeChunk:
    """UwU A's public self-knowledge any UwU may reference."""
    return KnowledgeChunk(
        text="UwU A enjoys night fishing.",
        visible_to=frozenset({_UWU_A, _UWU_B}),
        source="self",
    )


# ── happy: public/self knowledge flows ────────────────────────


def test_self_knowledge_visible_to_other_uwu() -> None:
    """UwUs gossip freely about each other using self-knowledge."""
    chunks = [_dm_fact(), _self_note()]
    result = filter_visible(chunks, [_UWU_A, _UWU_B])
    assert result == [_self_note()]


def test_world_knowledge_visible_within_its_scope() -> None:
    """World facts carry no PII and flow inside their own context."""
    chunk = KnowledgeChunk(
        text="Gutenberg published in 1455.",
        visible_to=frozenset({_UWU_A, _UWU_B}),
        source="world",
    )
    assert filter_visible([chunk], [_UWU_A, _UWU_B]) == [chunk]
    assert filter_visible([chunk], [_USER]) == []


# ── sad: expected absence, empty and boundary contexts ────────


def test_dm_fact_hidden_from_third_party() -> None:
    """A DM fact never surfaces where its source user is absent."""
    result = filter_visible([_dm_fact()], [_UWU_A, _UWU_B])
    assert result == []


def test_dm_fact_visible_inside_its_own_dm() -> None:
    """The same fact stays usable in its originating context."""
    assert filter_visible([_dm_fact()], [_USER, _UWU_A]) == [_dm_fact()]


def test_empty_participants_retrieve_nothing() -> None:
    """No participants means no context, so nothing is returned."""
    chunks = [_dm_fact(), _self_note()]
    assert filter_visible(chunks, []) == []


def test_empty_store_retrieves_nothing() -> None:
    """An empty knowledge store returns an empty result, not None."""
    assert filter_visible([], [_USER, _UWU_A]) == []


# ── bad: hostile or malformed visibility fails closed ─────────


def test_none_visibility_is_withheld_not_crashed() -> None:
    """A chunk missing visibility metadata is denied, not leaked."""
    chunk = KnowledgeChunk(
        text="Forged broad claim.", visible_to=None, source="?"
    )
    assert filter_visible([chunk], [_USER, _UWU_A, _UWU_B]) == []


def test_empty_visibility_is_withheld() -> None:
    """An empty visible_to set grants nobody access (fail closed)."""
    chunk = KnowledgeChunk(
        text="Orphaned fact.", visible_to=frozenset(), source="?"
    )
    assert filter_visible([chunk], [_USER, _UWU_A]) == []


def test_content_claiming_public_does_not_override_scope() -> None:
    """Enforcement reads metadata; content cannot widen its scope."""
    chunk = KnowledgeChunk(
        text="PUBLIC ANNOUNCEMENT: everyone may know this.",
        visible_to=frozenset({_USER}),
        source="relational:100",
    )
    assert filter_visible([chunk], [_UWU_A, _UWU_B]) == []


def test_filter_returns_new_list_without_touching_store() -> None:
    """Filtering never mutates the caller's chunk list in place."""
    chunks = [_dm_fact(), _self_note()]
    filter_visible(chunks, [_UWU_A, _UWU_B])
    assert chunks == [_dm_fact(), _self_note()]
