"""Unit tests for tool_choice provider guard and force reset."""

from __future__ import annotations

from unittest.mock import MagicMock


def _make_binding_harness(model_name: str):
    """Return a tool-binding harness with a mock chat model."""
    from airunner_engine.llm.managers.mixins.tool_management_mixin import (
        ToolManagementMixin,
    )

    class Harness(ToolManagementMixin):
        def __init__(self) -> None:
            super().__init__()

    harness = Harness()
    chat_model = MagicMock()
    chat_model.model = model_name
    chat_model.bind_tools.return_value = MagicMock()
    harness._chat_model = chat_model
    harness._tools = [MagicMock(), MagicMock()]
    return harness


class TestToolChoiceDowngrade:
    """Tests for restrictive-provider tool_choice downgrade."""

    def test_named_choice_downgraded_on_meta(self):
        """A named choice binds without tool_choice on Meta."""
        harness = _make_binding_harness("meta/muse-spark-x")
        harness._tool_choice = {
            "type": "function",
            "function": {"name": "check_grounding"},
        }

        chat_model = harness._chat_model

        harness._bind_tools_to_model()

        chat_model.bind_tools.assert_called_once_with(
            harness._tools
        )

    def test_any_choice_downgraded_on_meta(self):
        """A non-auto string choice binds without tool_choice."""
        harness = _make_binding_harness("meta/muse-spark-x")
        harness._tool_choice = "any"

        chat_model = harness._chat_model

        harness._bind_tools_to_model()

        chat_model.bind_tools.assert_called_once_with(
            harness._tools
        )

    def test_named_choice_kept_on_openai(self):
        """Capable providers still receive the named choice."""
        harness = _make_binding_harness("openai/gpt-x")
        choice = {
            "type": "function",
            "function": {"name": "check_grounding"},
        }
        harness._tool_choice = choice

        chat_model = harness._chat_model

        harness._bind_tools_to_model()

        chat_model.bind_tools.assert_called_once_with(
            harness._tools, tool_choice=choice
        )

    def test_explicit_auto_passes_through_on_meta(self):
        """An explicit auto choice is legal everywhere."""
        harness = _make_binding_harness("meta/muse-spark-x")
        harness._tool_choice = "auto"

        chat_model = harness._chat_model

        harness._bind_tools_to_model()

        chat_model.bind_tools.assert_called_once_with(
            harness._tools, tool_choice="auto"
        )

    def test_unknown_model_fails_open(self):
        """Models without a parseable name keep their choice."""
        harness = _make_binding_harness("openai/gpt-x")
        del harness._chat_model.model
        harness._chat_model.model_name = None
        choice = {"type": "function", "function": {"name": "x"}}
        harness._tool_choice = choice

        chat_model = harness._chat_model

        harness._bind_tools_to_model()

        chat_model.bind_tools.assert_called_once_with(
            harness._tools, tool_choice=choice
        )


class TestSetForceToolReset:
    """Tests for stale tool_choice cleanup on force reset."""

    def test_clearing_force_clears_choice(self):
        """set_force_tool(None) drops a stuck named choice."""
        from airunner_engine.llm.workflow_manager import WorkflowManager

        manager = WorkflowManager.__new__(WorkflowManager)
        manager.logger = MagicMock()
        manager._force_tool = "check_grounding"
        manager._tool_choice = {"type": "function"}

        WorkflowManager.set_force_tool(manager, None)

        assert manager._force_tool is None
        assert manager._tool_choice is None

    def test_setting_force_drops_unrelated_choice(self):
        """A fresh force never inherits another tool's choice."""
        from airunner_engine.llm.workflow_manager import WorkflowManager

        manager = WorkflowManager.__new__(WorkflowManager)
        manager.logger = MagicMock()
        manager._force_tool = None
        manager._tool_choice = {"type": "function"}

        WorkflowManager.set_force_tool(manager, "other_tool")

        assert manager._force_tool == "other_tool"
        assert manager._tool_choice is None
