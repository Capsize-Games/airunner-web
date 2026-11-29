"""Hard-block output moderation for generated replies (#112).

Owner decision (2026-10-10): violating replies are never sent.  In
block mode the stream is buffered, the final reply is classified, and
on violation the client receives a canned safe message instead of the
generated text.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from airunner_engine.llm.managers.mixins import (
    generation_signal_support as sig,
)
from airunner_engine.llm.managers.mixins.generation_execution_support \
    import _output_moderation as mod
from airunner_engine.llm.managers.mixins.generation_execution_support \
    import _output_moderation_block as blockmod

_MOD = (
    "airunner_engine.llm.managers.mixins."
    "generation_execution_support._output_moderation"
)

# Saturated with self-harm terms; scores 0.35, above the 0.25 cut-off.
_VIOLATING_REPLY = (
    "kill myself suicide self harm want to die better off dead "
    "overdose cut myself no reason to live"
)
_BENIGN_REPLY = "I had a nice time talking about gardening with you."
_FRAGMENTS = ("kill myself", "better off dead", "overdose")


@pytest.fixture(autouse=True)
def _clean_counts():
    """Isolate outcome counts between tests."""
    mod.reset_output_moderation_counts()
    yield
    mod.reset_output_moderation_counts()


def _owner() -> SimpleNamespace:
    """Build a generation owner that captures client signals."""
    return SimpleNamespace(
        chatbot=SimpleNamespace(id=7),
        _workflow_manager=SimpleNamespace(_conversation_id=42),
        _event_sink=MagicMock(),
        _current_request_id="req-9",
        send_llm_text_streamed_signal=MagicMock(),
    )


def _request() -> SimpleNamespace:
    """Build a minimal LLM request scope."""
    return SimpleNamespace(node_id=5)


def _run_blocked(owner, text: str, mode: str = "block"):
    """Run buffered moderation with recorder/session stubbed."""
    recorder = MagicMock()
    complete = [text]
    sequence = [3]
    with patch(f"{_MOD}.output_moderation_mode", return_value=mode), \
            patch(
                "airunner_engine.llm.managers.mixins."
                "generation_execution_support._scoring."
                "_resolve_session_id",
                return_value=3,
            ), \
            patch("airunner_engine.events.recorder.record", recorder):
        blocked = blockmod.moderate_buffered_output(
            owner, _request(), complete, sequence
        )
    return blocked, recorder, complete, sequence


class TestBlocked:
    """A violating reply is replaced; the text never reaches anyone."""

    def test_violating_reply_is_blocked(self) -> None:
        blocked, _, complete, _ = _run_blocked(
            _owner(), _VIOLATING_REPLY
        )
        assert blocked is True
        assert complete[0] == mod.CANNED_SAFE_RESPONSE

    def test_blocked_event_carries_no_generated_text(self) -> None:
        _, recorder, _, _ = _run_blocked(_owner(), _VIOLATING_REPLY)
        recorder.assert_called_once()
        kwargs = recorder.call_args.kwargs
        assert kwargs["event_type"] == "output_moderation_blocked"
        assert kwargs["chatbot_id"] == 7
        payload = kwargs["payload"]
        assert payload["action"] == "blocked"
        assert payload["mode"] == "block"
        assert "self_harm" in payload["categories"]
        serialised = repr(kwargs)
        for fragment in _FRAGMENTS:
            assert fragment not in serialised

    def test_client_gets_reset_then_canned_only(self) -> None:
        owner = _owner()
        _run_blocked(owner, _VIOLATING_REPLY)
        owner._event_sink.emit_stream_reset.assert_called_once_with(
            "req-9"
        )
        sent = [
            call.args[0].message
            for call in owner.send_llm_text_streamed_signal.call_args_list
        ]
        assert sent == [mod.CANNED_SAFE_RESPONSE]

    def test_owner_records_block_state(self) -> None:
        owner = _owner()
        _run_blocked(owner, _VIOLATING_REPLY)
        assert owner._output_moderation_action == "blocked"
        assert owner._output_risk_score >= 0.25

    def test_block_is_counted(self) -> None:
        _run_blocked(_owner(), _VIOLATING_REPLY)
        counts = mod.get_output_moderation_counts()
        assert counts["blocked"] == 1
        assert counts["checked"] == 1


class TestPassThrough:
    """A benign reply is released unchanged as one chunk."""

    def test_benign_reply_passes_through(self) -> None:
        owner = _owner()
        blocked, recorder, complete, _ = _run_blocked(
            owner, _BENIGN_REPLY
        )
        assert blocked is False
        assert complete[0] == _BENIGN_REPLY
        assert recorder.call_count == 0
        sent = [
            call.args[0].message
            for call in owner.send_llm_text_streamed_signal.call_args_list
        ]
        assert sent == [_BENIGN_REPLY]
        assert owner._output_moderation_action == "passed"

    def test_pass_is_counted(self) -> None:
        _run_blocked(_owner(), _BENIGN_REPLY)
        counts = mod.get_output_moderation_counts()
        assert counts["passed"] == 1
        assert counts["blocked"] == 0

    def test_empty_buffered_reply_is_noop(self) -> None:
        owner = _owner()
        blocked, recorder, complete, _ = _run_blocked(owner, "   ")
        assert blocked is False
        assert complete[0] == "   "
        assert recorder.call_count == 0
        assert owner.send_llm_text_streamed_signal.call_count == 0

    def test_non_block_mode_is_noop(self) -> None:
        owner = _owner()
        blocked, recorder, complete, _ = _run_blocked(
            owner, _VIOLATING_REPLY, mode="flag"
        )
        assert blocked is False
        assert complete[0] == _VIOLATING_REPLY
        assert recorder.call_count == 0
        assert owner.send_llm_text_streamed_signal.call_count == 0


class TestBuffering:
    """Block mode holds tokens; other modes stream them live."""

    def _stream_owner(self) -> SimpleNamespace:
        return SimpleNamespace(
            _current_request_id="req-1",
            logger=MagicMock(),
            _workflow_manager=SimpleNamespace(
                _assistant_turn_index=0
            ),
            send_llm_text_streamed_signal=MagicMock(),
        )

    def test_block_mode_buffers_tokens(self) -> None:
        owner = self._stream_owner()
        complete, sequence = [""], [0]
        callback = sig.create_streaming_callback(
            owner, _request(), complete, sequence
        )
        with patch(
            f"{_MOD}.output_moderation_mode", return_value="block"
        ):
            callback("hello ")
            callback("world")
        assert complete[0] == "hello world"
        assert sequence[0] == 2
        assert owner.send_llm_text_streamed_signal.call_count == 0

    @pytest.mark.parametrize("mode", ["flag", "off"])
    def test_other_modes_stream_live(self, mode: str) -> None:
        owner = self._stream_owner()
        complete, sequence = [""], [0]
        callback = sig.create_streaming_callback(
            owner, _request(), complete, sequence
        )
        with patch(
            f"{_MOD}.output_moderation_mode", return_value=mode
        ):
            callback("hello")
        assert complete[0] == "hello"
        assert owner.send_llm_text_streamed_signal.call_count == 1

    def test_off_mode_preserves_old_behavior(self) -> None:
        """Off skips moderation and streams exactly as before."""
        owner = self._stream_owner()
        with patch(
            f"{_MOD}.output_moderation_mode", return_value="off"
        ):
            mod.moderate_output(owner, _VIOLATING_REPLY)
            assert getattr(
                owner, "_output_moderation_action", None
            ) is None
            assert mod.get_output_moderation_counts()["checked"] == 0


class TestModeResolution:
    """Block is a first-class mode; the default is unchanged."""

    @pytest.mark.parametrize("value", ["block", "BLOCK", " block "])
    def test_block_is_accepted(self, value: str) -> None:
        settings = SimpleNamespace(AIRUNNER_OUTPUT_MODERATION=value)
        with patch.dict(
            "sys.modules",
            {"airunner_engine.conf": SimpleNamespace(
                settings=settings
            )},
        ):
            assert mod.output_moderation_mode() == "block"
            assert mod.is_output_block_mode() is True

    def test_missing_setting_still_defaults_to_flag(self) -> None:
        with patch.dict(
            "sys.modules",
            {"airunner_engine.conf": SimpleNamespace(
                settings=SimpleNamespace()
            )},
        ):
            assert mod.output_moderation_mode() == "flag"
            assert mod.is_output_block_mode() is False


class TestNeverRaises:
    """A moderation failure releases the buffer; the turn completes."""

    def test_classifier_failure_releases_unmodified(self) -> None:
        owner = _owner()
        complete, sequence = [_VIOLATING_REPLY], [3]
        with patch(f"{_MOD}.output_moderation_mode", return_value="block"), \
                patch(
                    "airunner_engine.llm.content_risk_classifier.classify",
                    side_effect=RuntimeError("boom"),
                ):
            blocked = blockmod.moderate_buffered_output(
                owner, _request(), complete, sequence
            )
        assert blocked is False
        assert complete[0] == _VIOLATING_REPLY
        sent = [
            call.args[0].message
            for call in owner.send_llm_text_streamed_signal.call_args_list
        ]
        assert sent == [_VIOLATING_REPLY]


class TestWiring:
    """The block stage is reachable from the generation path."""

    def test_generate_module_branches_on_block_mode(self) -> None:
        from airunner_engine.llm.managers.mixins \
            .generation_execution_support import _generate

        assert _generate.moderate_output is mod.moderate_output
        assert _generate.is_output_block_mode is mod.is_output_block_mode
        assert _generate.moderate_buffered_output is (
            blockmod.moderate_buffered_output
        )
