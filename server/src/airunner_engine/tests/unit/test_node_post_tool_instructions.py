"""Tests for NodePostToolInstructionsHelper turn-scoping fix.

Validates that ``add_post_tool_instructions`` only considers
``ToolMessage`` objects from the *current turn* (after the last
``HumanMessage``) — stale tool results from earlier turns must not
trigger post-tool instructions or relevance checks.
"""

from __future__ import annotations

from unittest.mock import MagicMock

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_owner() -> MagicMock:
    """Build a minimal mock workflow manager."""
    owner = MagicMock()
    owner.logger = MagicMock()
    owner._chat_model = MagicMock()
    owner._chat_model.tool_calling_mode = "react"
    return owner


def _make_helper():
    """Return (helper, owner) with a real NodePostToolInstructionsHelper."""
    from airunner_engine.llm.managers.mixins import (
        node_post_tool_instructions_helper as _mod,
    )

    owner = _make_owner()
    helper = _mod.NodePostToolInstructionsHelper(owner)
    return helper, owner


# ---------------------------------------------------------------------------
# _messages_this_turn
# ---------------------------------------------------------------------------


class TestMessagesThisTurn:
    """Unit tests for _messages_this_turn slicing."""

    def test_returns_messages_after_last_human(self) -> None:
        helper, _ = _make_helper()
        HelperClass = type(helper)

        msgs = [
            HumanMessage(content="turn 1"),
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "a", "name": "search", "args": {}},
                ],
            ),
            ToolMessage(content="old result", tool_call_id="a"),
            AIMessage(content="turn 1 answer"),
            HumanMessage(content="turn 2"),
            AIMessage(content="turn 2 answer"),
        ]

        result = HelperClass._messages_this_turn(msgs)
        assert len(result) == 1
        assert result[0].content == "turn 2 answer"

    def test_no_human_message_returns_full_list(self) -> None:
        helper, _ = _make_helper()
        HelperClass = type(helper)

        msgs = [
            AIMessage(content="system"),
            ToolMessage(content="data", tool_call_id="x"),
        ]

        result = HelperClass._messages_this_turn(msgs)
        assert len(result) == 2

    def test_last_is_human_returns_empty(self) -> None:
        helper, _ = _make_helper()
        HelperClass = type(helper)

        msgs = [HumanMessage(content="only human")]
        result = HelperClass._messages_this_turn(msgs)
        assert len(result) == 0


# ---------------------------------------------------------------------------
# add_post_tool_instructions — regression tests
# ---------------------------------------------------------------------------


class TestAddPostToolInstructionsTurnScoping:
    """add_post_tool_instructions ignores stale ToolMessages."""

    def test_no_instruction_when_only_stale_tool_messages(self) -> None:
        """Turn 2 has no tool call — must not inject post-tool text."""
        helper, owner = _make_helper()
        system_prompt = "You are a helpful assistant."

        trimmed = [
            HumanMessage(content="turn 1 question"),
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "a", "name": "search_news", "args": {}},
                ],
            ),
            ToolMessage(content="turn 1 search result", tool_call_id="a"),
            AIMessage(content="turn 1 answer"),
            HumanMessage(content="surprising follow-up comment"),
            AIMessage(content="turn 2 answer so far"),
        ]

        result = helper.add_post_tool_instructions(system_prompt, trimmed)

        assert result == system_prompt, (
            f"Expected unchanged system_prompt, got: {result}"
        )

    def test_instruction_preserved_when_tool_called_this_turn(
        self,
    ) -> None:
        """Turn with a real tool call still gets post-tool instructions."""
        helper, owner = _make_helper()
        helper._results_are_relevant = MagicMock(return_value=True)

        system_prompt = "You are a helpful assistant."

        trimmed = [
            HumanMessage(content="search for reviews"),
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "b", "name": "search_news", "args": {}},
                ],
            ),
            ToolMessage(content="Found great reviews.", tool_call_id="b"),
        ]

        result = helper.add_post_tool_instructions(system_prompt, trimmed)

        assert result != system_prompt
        assert "USE TOOL RESULTS" in result

    def test_last_tool_name_scoped_to_current_turn(self) -> None:
        """_last_tool_name returns None when only stale tool calls exist."""
        helper, _ = _make_helper()
        HelperClass = type(helper)

        turn_messages = [
            HumanMessage(content="turn 2 follow-up"),
            AIMessage(content="turn 2 answer"),
        ]

        result = HelperClass._last_tool_name(turn_messages)
        assert result is None, f"Expected None, got {result}"

    def test_build_instruction_counts_only_this_turn(self) -> None:
        """tool_call_count and scrape_attempts only count current turn."""
        helper, owner = _make_helper()
        owner._response_format = None
        owner._force_tool = None

        trimmed = [
            HumanMessage(content="turn 1"),
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "x", "name": "scrape_website", "args": {}},
                ],
            ),
            ToolMessage(content="data", tool_call_id="x"),
            AIMessage(content="turn 1 answer"),
            HumanMessage(content="turn 2 — no tool call"),
        ]

        turn = helper._messages_this_turn(trimmed)
        tool = helper._tool_messages(turn)

        assert len(turn) == 0
        assert len(tool) == 0


# ---------------------------------------------------------------------------
# Code-mode continuation (multi-step agentic work)
# ---------------------------------------------------------------------------


class TestCodeModeContinuation:
    """A successful code tool in code mode must NOT force-stop."""

    def _code_mode_owner(self) -> MagicMock:
        """Return an owner with a workflow manager exposing conv_id 7."""
        owner = _make_owner()
        wm = MagicMock()
        wm._conversation_id = 7
        owner._workflow_manager = wm
        return owner

    def test_code_mode_returns_continue_instruction(self) -> None:
        """In code mode, a successful code-mode-classified tool yields
        CONTINUE WORKING, not TASK COMPLETED.

        ``is_code_mode_tool`` is patched directly rather than relying
        on a real extension's tool name, so this stays a self-
        contained unit test of _default_instruction's own branching —
        which extension (if any) classifies a given tool name is a
        separate concern, covered in test_extension_tool_
        contributions.py.
        """
        from unittest.mock import patch

        import airunner_engine.llm.managers.mixins.node_post_tool_instructions_helper as _mod

        owner = self._code_mode_owner()
        helper = _mod.NodePostToolInstructionsHelper(owner)

        turn = [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "t1", "name": "some_code_tool", "args": {}},
                ],
            ),
            ToolMessage(content="3", tool_call_id="t1"),
        ]
        with patch.object(
            _mod, "_is_code_mode_tool", return_value=True,
        ), patch(
            "airunner_engine.llm.managers.mixins."
            "code_mode_detection.code_mode_active_for_owner",
            return_value=True,
        ):
            result = helper._default_instruction([], turn, turn)
        assert "CONTINUE WORKING" in result
        assert "call the next tool NOW" in result

    def test_non_code_mode_still_force_stops(self) -> None:
        """Outside code mode, a task-completing tool still returns the
        TASK COMPLETED instruction. Same patching rationale as the
        test above."""
        from unittest.mock import patch

        import airunner_engine.llm.managers.mixins.node_post_tool_instructions_helper as _mod

        owner = self._code_mode_owner()
        helper = _mod.NodePostToolInstructionsHelper(owner)

        turn = [
            AIMessage(
                content="",
                tool_calls=[
                    {"id": "t1", "name": "some_code_tool", "args": {}},
                ],
            ),
            ToolMessage(content="ok", tool_call_id="t1"),
        ]
        with patch.object(
            _mod, "_is_code_mode_tool", return_value=True,
        ), patch(
            "airunner_engine.llm.managers.mixins."
            "code_mode_detection.code_mode_active_for_owner",
            return_value=False,
        ):
            result = helper._default_instruction([], turn, turn)
        assert "TASK COMPLETED" in result


# ---------------------------------------------------------------------------
# _resolve_fast_model
# ---------------------------------------------------------------------------


class TestResolveFastModel:
    """The relevance gate never burns a cloud flagship for YES/NO."""

    @staticmethod
    def _cloud_settings():
        from types import SimpleNamespace

        return SimpleNamespace(
            use_openrouter=True,
            use_openai=False,
            use_deepinfra=False,
        )

    @staticmethod
    def _local_settings():
        from types import SimpleNamespace

        return SimpleNamespace(
            use_openrouter=False,
            use_openai=False,
            use_deepinfra=False,
            use_local_llm=True,
        )

    def test_dedicated_classifier_wins_over_cloud(self) -> None:
        """A configured TOOL_CLASSIFICATION model is always used."""
        helper, owner = _make_helper()
        dedicated = MagicMock()
        owner._specialized_chat_models = {
            "TOOL_CLASSIFICATION": dedicated,
        }
        owner.llm_settings = self._cloud_settings()

        assert helper._resolve_fast_model() is dedicated

    def test_cloud_without_dedicated_skips(self) -> None:
        """No classifier + cloud dialogue returns None (assume relevant)."""
        helper, owner = _make_helper()
        owner._specialized_chat_models = {}
        owner.llm_settings = self._cloud_settings()

        assert helper._resolve_fast_model() is None

    def test_local_falls_back_to_chat_model(self) -> None:
        """Local deployments keep the old dialogue-model fallback."""
        helper, owner = _make_helper()
        owner._specialized_chat_models = {}
        owner.llm_settings = self._local_settings()
        owner._original_chat_model = None

        assert helper._resolve_fast_model() is owner._chat_model


# ---------------------------------------------------------------------------
# Proxy-tool failures must never read as task completion
# ---------------------------------------------------------------------------


class TestProxyToolErrorDetection:
    """Unregistered-project and gate results are failures, not success."""

    UNREGISTERED = (
        "'None' isn't a registered project. Registered projects: "
        "none yet. Ask the user to confirm the exact repo path, "
        "then call register_headlesscode_project to add it (they "
        "can also add one in settings)."
    )

    @staticmethod
    def _failure_contents() -> list[str]:
        """Return one sample per known proxy failure shape."""
        return [
            TestProxyToolErrorDetection.UNREGISTERED,
            "Tool error: Connection refused",
            (
                "CONFIRM_REQUIRED: starting a headlesscode session "
                "on 'x' spends prepaid code credits."
            ),
            "HOST_EXEC_CONSENT::{\"command\": \"reboot\"}",
            "<host-exec> denied: user declined",
            (
                "I can't start a headlesscode session — no code "
                "credits left."
            ),
            "I couldn't start that session — session context is off.",
            (
                "I can't register '/nope': it doesn't exist or "
                "isn't a directory."
            ),
        ]

    def test_tool_succeeded_false_for_proxy_errors(self) -> None:
        """Every proxy failure shape reads as not-succeeded."""
        helper, _ = _make_helper()
        for content in self._failure_contents():
            message = ToolMessage(content=content, tool_call_id="t1")
            assert helper._tool_succeeded([message]) is False

    def test_error_instruction_covers_proxy_errors(self) -> None:
        """Proxy failures get recovery text without workflow tools."""
        from unittest.mock import patch

        helper, _ = _make_helper()
        message = ToolMessage(
            content=self.UNREGISTERED, tool_call_id="t1"
        )
        with patch(
            "airunner_engine.llm.managers.mixins."
            "code_mode_detection.code_mode_active_for_owner",
            return_value=False,
        ):
            text = helper._error_instruction([message])
        assert text != ""
        assert "transition_phase" not in text
        assert "add_todo_item" not in text
        assert "TASK COMPLETED" not in text

    def test_read_tool_success_does_not_complete(self) -> None:
        """A successful read continues the turn; it never completes it."""
        from unittest.mock import patch

        helper, _ = _make_helper()
        turn = [
            HumanMessage(content="run the tests"),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "t1",
                        "name": "list_registered_projects",
                        "args": {},
                    },
                ],
            ),
            ToolMessage(
                content="headlesscode (/home/user/Projects/hc)",
                tool_call_id="t1",
            ),
        ]
        with (
            patch(
                "airunner_engine.llm.managers.mixins."
                "code_mode_detection.code_mode_active_for_owner",
                return_value=False,
            ),
            patch(
                "airunner_engine.llm.managers.mixins."
                "node_post_tool_instructions_helper._is_code_mode_tool",
                return_value=True,
            ),
            patch(
                "airunner_engine.llm.managers.concerns."
                "relevance_check.check_relevance",
                return_value=True,
            ),
        ):
            text = helper._default_instruction([], turn, [turn[2]])
        assert "TASK COMPLETED" not in text
        assert "USE TOOL RESULTS" in text

    def test_no_task_completed_for_proxy_error(self) -> None:
        """End to end: an unregistered result never completes the task."""
        from unittest.mock import patch

        helper, _ = _make_helper()
        turn = [
            HumanMessage(content="run the tests"),
            AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "t1",
                        "name": "execute_command",
                        "args": {},
                    },
                ],
            ),
            ToolMessage(
                content=self.UNREGISTERED, tool_call_id="t1"
            ),
        ]
        with patch(
            "airunner_engine.llm.managers.mixins."
            "code_mode_detection.code_mode_active_for_owner",
            return_value=False,
        ):
            text = helper.get_post_tool_instruction_text(turn)
        assert "TASK COMPLETED" not in text
        assert "DO NOT" in text
