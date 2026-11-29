"""Tests for command-tool routing in _tool_only_fallback.

The framework discovers the project override through loaded
extension configs: command tools must route to an extension's
fallback so the raw diagnostic never leaks, and with no extension
loaded the framework generic text stays unchanged. A stub config
stands in for the project extension here — engine unit tests must
not reference product packages; the real project text is covered
by that project's own fallback-response tests.
"""

from __future__ import annotations

import os
from unittest.mock import patch

import pytest
from langchain_core.messages import AIMessage

from airunner_engine.llm.managers.mixins.generation_response_support import (
    _tool_only_fallback,
    fallback_response_for_empty_result,
)

_STUB_LINE = "stub-extension fallback wins"


class _StubExtension:
    """Minimal extension config supplying a fallback message."""

    name = "testext"

    @staticmethod
    def tool_only_fallback_message(effective_tools: list[str]) -> str:
        return _STUB_LINE


@pytest.fixture()
def _stub_extension_loaded() -> None:
    """Register the stub config, then remove it.

    The loader is a process-global singleton; later tests must not
    see this fixture's registration.
    """
    from airunner_engine.extensions.loader import get_loader

    loader = get_loader()
    loader.configs["testext"] = _StubExtension()
    yield
    loader.configs.pop("testext", None)


def _execute_command_turn() -> dict:
    """Return a result dict whose final AIMessage calls execute_command
    with empty content and records it as executed (the runtime shape —
    the workflow manager records executed tools in additional_kwargs)."""
    ai_msg = AIMessage(
        content="",
        tool_calls=[],
        additional_kwargs={"executed_tools": ["execute_command"]},
    )
    ai_msg.tool_calls = [{"name": "execute_command", "args": {}}]
    return {"messages": [ai_msg]}


def test_execute_command_routes_to_project_override(
    _stub_extension_loaded: None,
) -> None:
    """With an extension loaded, execute_command gets its line —
    never the raw diagnostic."""
    result = _tool_only_fallback(["execute_command"])
    assert _STUB_LINE in result
    assert "execute_command" not in result
    assert "non-mutating" not in result.lower()


def test_execute_command_empty_result_uses_override(
    _stub_extension_loaded: None,
) -> None:
    """fallback_response_for_empty_result with execute_command tool_calls
    returns the extension override, not the raw diagnostic."""
    result = fallback_response_for_empty_result(_execute_command_turn(), [])
    assert _STUB_LINE in result
    assert "attempted a tool-based response" not in result


def test_execute_command_without_project_uses_framework_generic() -> None:
    """Without an importable project module, execute_command falls back
    to the framework generic text (a deployment with no such project extension is unchanged)."""
    old_project = os.environ.get("AIRUNNER_PROJECT")
    os.environ["AIRUNNER_PROJECT"] = ""
    try:
        with patch(
            "airunner_engine.llm.managers.mixins."
            "generation_response_support._try_project_fallback",
            return_value="",
        ):
            result = _tool_only_fallback(["execute_command"])
    finally:
        if old_project is None:
            os.environ.pop("AIRUNNER_PROJECT", None)
        else:
            os.environ["AIRUNNER_PROJECT"] = old_project
    assert "non-mutating" in result.lower()
    assert "execute_command" in result


def test_read_only_code_tool_routes_to_override(
    _stub_extension_loaded: None,
) -> None:
    """list_registered_projects (added to READ_ONLY_TASK_TOOLS) routes
    to the project override too."""
    result = _tool_only_fallback(["list_registered_projects"])
    assert result == _STUB_LINE
    assert "list_registered_projects" not in result
