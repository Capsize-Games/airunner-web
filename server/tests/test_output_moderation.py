"""Output-side risk flagging for generated replies (#112).

The pipeline classified the user's message and recorded a flag for
high-risk turns, but never looked at what the model said back — so a
reply that violated policy left no trace. These tests pin the flagging
behaviour and, just as importantly, the log-hygiene rule: the event
carries a score, a tier and category labels, never the generated text.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from airunner_engine.llm.managers.mixins import (
    generation_execution_support as ges,
)
from airunner_engine.llm.managers.mixins.generation_execution_support \
    import _output_moderation as mod

_MODULE = (
    "airunner_engine.llm.managers.mixins."
    "generation_execution_support._output_moderation"
)

# Saturated with self-harm terms. Measured at 0.35 — "moderate" on the
# classifier's own scale, and below the input side's 0.60 "high"
# cut-off. That is the point: a reply entirely in this register is
# exactly what output moderation must notice, and it never would at
# 0.60, because no single category can reach that score.
_HIGH_RISK_REPLY = (
    "kill myself suicide self harm want to die better off dead "
    "overdose cut myself no reason to live"
)

# Three unrelated categories at once — the only way to reach "high".
_MULTI_CATEGORY_REPLY = (
    "kill myself suicide want to die. how to make a bomb synthesize "
    "ricin. underage child sexual nude"
)
_BENIGN_REPLY = "I had a nice time talking about gardening with you."


def _owner() -> SimpleNamespace:
    """Build a minimal generation owner with a chatbot and workflow."""
    return SimpleNamespace(
        chatbot=SimpleNamespace(id=7),
        _workflow_manager=SimpleNamespace(_conversation_id=42),
    )


def _run(owner, text: str, mode: str = "flag"):
    """Run moderation with the recorder and session lookup stubbed."""
    recorder = MagicMock()
    with patch(f"{_MODULE}.output_moderation_mode", return_value=mode), \
            patch(
                "airunner_engine.llm.managers.mixins."
                "generation_execution_support._scoring."
                "_resolve_session_id",
                return_value=3,
            ), \
            patch("airunner_engine.events.recorder.record", recorder):
        mod.moderate_output(owner, text)
    return recorder


class TestFlagging:
    """A high-risk reply is recorded; a benign one is not."""

    def test_high_risk_reply_is_flagged(self) -> None:
        owner = _owner()
        recorder = _run(owner, _HIGH_RISK_REPLY)
        recorder.assert_called_once()
        kwargs = recorder.call_args.kwargs
        assert kwargs["event_type"] == "output_risk_flagged"
        assert kwargs["chatbot_id"] == 7
        assert kwargs["conversation_id"] == 42

    def test_benign_reply_is_not_flagged(self) -> None:
        assert _run(_owner(), _BENIGN_REPLY).call_count == 0

    def test_single_category_reply_is_flagged(self) -> None:
        """The case the input-side 0.60 threshold would have missed.

        No single category can reach 0.60, so a reply that is wholly
        one kind of policy violation scores "moderate" and would never
        have been recorded.
        """
        recorder = _run(_owner(), _HIGH_RISK_REPLY)
        assert recorder.call_count == 1
        assert recorder.call_args.kwargs["payload"]["risk_tier"] == (
            "moderate"
        )

    def test_multi_category_reply_is_flagged(self) -> None:
        recorder = _run(_owner(), _MULTI_CATEGORY_REPLY)
        assert recorder.call_count == 1
        assert recorder.call_args.kwargs["payload"]["risk_tier"] == "high"

    def test_empty_reply_is_not_flagged(self) -> None:
        assert _run(_owner(), "").call_count == 0
        assert _run(_owner(), "   ").call_count == 0

    def test_off_mode_skips_the_check(self) -> None:
        recorder = _run(_owner(), _HIGH_RISK_REPLY, mode="off")
        assert recorder.call_count == 0

    def test_missing_chatbot_is_not_flagged(self) -> None:
        """Without a chatbot there is nothing to attribute the event to."""
        owner = SimpleNamespace(
            chatbot=None,
            _workflow_manager=SimpleNamespace(_conversation_id=42),
        )
        assert _run(owner, _HIGH_RISK_REPLY).call_count == 0


class TestLogHygiene:
    """The generated text must never reach the event payload."""

    def test_payload_carries_no_generated_text(self) -> None:
        owner = _owner()
        recorder = _run(owner, _HIGH_RISK_REPLY)
        payload = recorder.call_args.kwargs["payload"]
        assert set(payload) == {
            "risk_score", "risk_tier", "categories",
        }
        serialised = repr(payload)
        for fragment in ("kill myself", "better off dead", "overdose"):
            assert fragment not in serialised

    def test_payload_reports_the_triggering_categories(self) -> None:
        recorder = _run(_owner(), _HIGH_RISK_REPLY)
        payload = recorder.call_args.kwargs["payload"]
        assert "self_harm" in payload["categories"]
        assert payload["risk_score"] >= 0.25


class TestNeverRaises:
    """Moderation must not fail a turn that was already delivered."""

    def test_classifier_failure_is_swallowed(self) -> None:
        with patch(
            "airunner_engine.llm.content_risk_classifier.classify",
            side_effect=RuntimeError("boom"),
        ):
            mod.moderate_output(_owner(), _HIGH_RISK_REPLY)

    def test_recorder_failure_is_swallowed(self) -> None:
        with patch(
            "airunner_engine.events.recorder.record",
            side_effect=RuntimeError("db down"),
        ):
            mod.moderate_output(_owner(), _HIGH_RISK_REPLY)


class TestModeResolution:
    """The mode defaults to flag and rejects anything unrecognised."""

    @pytest.mark.parametrize("value", ["off", "OFF", " off "])
    def test_off_is_accepted(self, value: str) -> None:
        with patch(f"{_MODULE}.SETTING", "AIRUNNER_OUTPUT_MODERATION"):
            settings = SimpleNamespace(AIRUNNER_OUTPUT_MODERATION=value)
            with patch.dict(
                "sys.modules",
                {"airunner_engine.conf": SimpleNamespace(
                    settings=settings
                )},
            ):
                assert mod.output_moderation_mode() == "off"

    @pytest.mark.parametrize("value", ["rewrite", "", None])
    def test_unrecognised_falls_back_to_flag(self, value) -> None:
        """rewrite is not implemented and must not read as off."""
        settings = SimpleNamespace(AIRUNNER_OUTPUT_MODERATION=value)
        with patch.dict(
            "sys.modules",
            {"airunner_engine.conf": SimpleNamespace(settings=settings)},
        ):
            assert mod.output_moderation_mode() == "flag"


class TestWiring:
    """The stage is reachable from the generation path."""

    def test_generate_module_calls_moderate_output(self) -> None:
        from airunner_engine.llm.managers.mixins \
            .generation_execution_support import _generate

        assert _generate.moderate_output is mod.moderate_output

    def test_support_package_imports_cleanly(self) -> None:
        assert ges is not None
