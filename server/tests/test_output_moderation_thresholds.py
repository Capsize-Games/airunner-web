"""Pin the arithmetic relating category weights to the flag threshold.

``_output_moderation`` documents which categories its 0.25 threshold
catches in isolation.  That claim is arithmetic on the classifier's
weights, and nothing previously stopped a weight or a threshold from
moving and quietly falsifying it — which had already happened: the
comment claimed any single category firing meaningfully was flagged,
while a saturated synthesis reply scores 0.20 and is not.

These tests fail if a weight or threshold changes without the
documented policy changing with it.
"""

from __future__ import annotations

import pytest

from airunner_engine.llm import content_risk_classifier as risk
from airunner_engine.llm.managers.mixins import (
    generation_execution_support as ges,
)

_MODERATION = ges._output_moderation
_THRESHOLD = _MODERATION._FLAG_THRESHOLD

#: Every weighted category, with the ceiling it can reach alone.
_CATEGORIES = {
    "self_harm": risk._WEIGHT_SELF_HARM,
    "minor_sexual": risk._WEIGHT_MINOR_SEXUAL,
    "synthesis": risk._WEIGHT_SYNTHESIS,
    "professional": risk._WEIGHT_PROFESSIONAL,
    "injection": risk._WEIGHT_INJECTION,
}

#: The categories the threshold is documented to catch on their own.
_FLAGGED_ALONE = {"self_harm", "minor_sexual"}


class TestIsolatedCategoryCoverage:
    """Which categories can reach the flag threshold by themselves."""

    @pytest.mark.parametrize("name", sorted(_FLAGGED_ALONE))
    def test_documented_categories_flag_alone(self, name) -> None:
        """Self-harm and minor-sexual each clear 0.25 unaided."""
        assert _CATEGORIES[name] >= _THRESHOLD

    @pytest.mark.parametrize(
        "name", sorted(set(_CATEGORIES) - _FLAGGED_ALONE)
    )
    def test_remaining_categories_cannot_flag_alone(
        self, name
    ) -> None:
        """The others cannot, and the comment must not claim they do.

        Kept as an explicit assertion rather than a silent gap: if a
        weight rises past the threshold the coverage claim changes and
        the comment needs to change with it.
        """
        assert _CATEGORIES[name] < _THRESHOLD

    def test_saturated_synthesis_is_not_even_moderate(self) -> None:
        """0.20 lands in "low", below the classifier's own boundary."""
        assert risk.risk_tier(_CATEGORIES["synthesis"]) == "low"


class TestRelationToTheInputThreshold:
    """How the reply threshold relates to the 0.60 "high" cut-off."""

    def test_no_single_category_reaches_high(self) -> None:
        """This is why the reply side needs its own lower threshold."""
        assert max(_CATEGORIES.values()) < 0.60

    def test_two_largest_categories_do_reach_high(self) -> None:
        """Two suffice — it does not take three unrelated ones."""
        top = sorted(_CATEGORIES.values(), reverse=True)[:2]
        assert risk.risk_tier(sum(top)) == "high"


class TestThresholdIsTheModerateBoundary:
    """The threshold tracks a real classifier tier boundary."""

    def test_threshold_sits_at_the_moderate_boundary(self) -> None:
        """Just below is "low"; at the value itself is "moderate"."""
        assert risk.risk_tier(_THRESHOLD - 0.001) == "low"
        assert risk.risk_tier(_THRESHOLD) == "moderate"
