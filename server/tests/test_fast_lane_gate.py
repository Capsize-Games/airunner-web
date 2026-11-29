"""Truth-table tests for the fast-lane trivial-turn gate.

Covers ``airunner_engine.llm.fast_lane``: each simple detector,
each trigger, the score boundary, the threshold source, and the
owner marker.  Uses the real detectors and scorer (both pure).
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from airunner_engine.llm.fast_lane import (
    has_fast_lane_trigger,
    is_trivial_turn,
    matches_simple_detector,
    prompt_complexity,
)

# Prompts verified against the real detectors + scorer (see plan
# §3b).  Scores: photosynthesis ~0.2411 (trivial), fun-fact
# ~0.2614 (over threshold, still matches the no-tool detector).
NEAR_BELOW = (
    "tell me another one about photosynthesis, mitochondria, "
    "and the genome, because biology is amazing and wonderful"
)
NEAR_ABOVE = (
    "give me a fun fact about superconductivity, "
    "ferromagnetism, and semiconductor capacitance in detail "
    "please"
)


def _lookup_owner(tool_names: list[str]) -> Any:
    """Return an owner stub with the given recent tool history."""
    history = SimpleNamespace(
        recent_tool_names=lambda window=10: list(tool_names)
    )
    memory = SimpleNamespace(message_history=history)
    workflow = SimpleNamespace(_memory=memory)
    return SimpleNamespace(_workflow_manager=workflow)


# ---------------------------------------------------------------------------
# Detectors: each simple detector yields a trivial turn
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "prompt",
    ["yo", "hello", "hi", "hey", "sup", "thanks", "thank you",
     "good morning", "good evening"],
)
def test_greeting_detector_is_trivial(prompt: str) -> None:
    """Simple greetings are trivial turns."""
    assert matches_simple_detector(prompt)
    assert not has_fast_lane_trigger(prompt)
    assert is_trivial_turn(prompt)


@pytest.mark.parametrize(
    "prompt",
    ["how are you", "who are you", "what is your name",
     "what can you do", "tell me a joke", "tell me another one",
     "like what", "make me laugh"],
)
def test_no_tool_detector_is_trivial(prompt: str) -> None:
    """Simple conversational prompts are trivial turns."""
    assert matches_simple_detector(prompt)
    assert not has_fast_lane_trigger(prompt)
    assert is_trivial_turn(prompt)


@pytest.mark.parametrize(
    "prompt",
    ["reply with a single word", "respond with one word only"],
)
def test_constrained_reply_is_trivial(prompt: str) -> None:
    """Constrained reply-shape prompts are trivial turns."""
    assert matches_simple_detector(prompt)
    assert not has_fast_lane_trigger(prompt)
    assert is_trivial_turn(prompt)


def test_greeting_length_cap_boundary() -> None:
    """The 40-char greeting cap rejects longer lookalikes."""
    ok_prompt = "good morning" + "!" * 28
    long_prompt = "good morning" + "!" * 29
    assert len(ok_prompt) == 40
    assert len(long_prompt) == 41
    assert is_trivial_turn(ok_prompt)
    assert not matches_simple_detector(long_prompt)
    assert not is_trivial_turn(long_prompt)


def test_no_match_is_not_trivial() -> None:
    """Prompts no detector matches take the full lane."""
    assert not matches_simple_detector("ok")
    assert not is_trivial_turn("ok")
    assert not is_trivial_turn("")
    assert not is_trivial_turn("   ")


# ---------------------------------------------------------------------------
# Triggers: each trigger vetoes an otherwise trivial turn
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "prompt",
    [
        "tell me a joke about a search engine",
        "tell me a joke about the weather",
        "tell me a story about remind me to call mom",
        "tell me a story about what did we talk about "
        "yesterday",
        "tell me a joke about 17 sheep and 8 goats",
        "tell me a joke, then draw me a picture of a cat",
        "tell me a joke about home server load",
    ],
)
def test_trigger_vetoes_trivial_turn(prompt: str) -> None:
    """Each tool trigger vetoes a detector-matching prompt."""
    assert matches_simple_detector(prompt)
    assert has_fast_lane_trigger(prompt)
    # Score pinned below the threshold so only the trigger
    # decides.
    assert not is_trivial_turn(prompt, complexity=0.05)
    control = "tell me a joke"
    assert is_trivial_turn(control, complexity=0.05)


@pytest.mark.parametrize(
    "prompt",
    [
        "search the web for rust",
        "what is the weather like in Chicago today",
        "remind me to call mom",
        "what did we talk about yesterday",
        "what is 17 plus 240",
        "draw me a picture of a sunset",
        "what is the home server load",
    ],
)
def test_trigger_detected_directly(prompt: str) -> None:
    """Each trigger phrase is detected on its own."""
    assert has_fast_lane_trigger(prompt)
    assert not is_trivial_turn(prompt)


def test_retry_after_lookup_vetoes_greeting() -> None:
    """A terse greeting after a lookup is NOT trivial."""
    owner = _lookup_owner(["search_news"])
    assert has_fast_lane_trigger("yo", owner)
    assert not is_trivial_turn("yo", owner)


def test_greeting_without_lookup_stays_trivial() -> None:
    """The same greeting with no recent lookup stays trivial."""
    assert is_trivial_turn("yo", _lookup_owner([]))
    assert is_trivial_turn("yo", _lookup_owner(["tell_joke"]))
    assert is_trivial_turn("yo", None)
    assert is_trivial_turn("yo", object())


def test_retry_phrase_without_detector() -> None:
    """Retry phrases match no detector, with or without lookup."""
    owner = _lookup_owner(["search_news"])
    assert not matches_simple_detector("try again")
    assert not is_trivial_turn("try again", owner)
    assert not is_trivial_turn("try again")


# ---------------------------------------------------------------------------
# Score boundary
# ---------------------------------------------------------------------------


def test_score_boundary_with_explicit_values() -> None:
    """Scores below the threshold pass; at/above fail."""
    assert is_trivial_turn("yo", complexity=0.2499)
    assert not is_trivial_turn("yo", complexity=0.25)
    assert not is_trivial_turn("yo", complexity=0.9)


def test_score_boundary_with_real_scorer() -> None:
    """Real near-boundary prompts land on the expected sides."""
    from airunner_engine.llm.complexity_scorer import classify
    from airunner_engine.llm.pipeline_loader import pipeline_config

    below = prompt_complexity(NEAR_BELOW)
    above = prompt_complexity(NEAR_ABOVE)
    assert below < 0.25
    assert above >= 0.25
    assert matches_simple_detector(NEAR_BELOW)
    assert matches_simple_detector(NEAR_ABOVE)
    assert is_trivial_turn(NEAR_BELOW)
    assert not is_trivial_turn(NEAR_ABOVE)
    # The below-threshold fixture's natural tier is NOT minimal,
    # so the tier pin is observable rather than a no-op.
    first = pipeline_config("DIALOGUE")["tiers"][0]["name"]
    assert classify(NEAR_BELOW)[1] != first


def test_explicit_threshold_wins() -> None:
    """An explicit threshold overrides the configured one."""
    assert is_trivial_turn("yo", complexity=0.5, threshold=0.6)
    assert not is_trivial_turn("yo", complexity=0.5,
                               threshold=0.4)


def test_gate_never_raises() -> None:
    """Garbage input degrades to the full lane, never raises."""
    assert not is_trivial_turn("", owner=object())
    assert not has_fast_lane_trigger("", owner=object())
    assert prompt_complexity("") == 0.0
