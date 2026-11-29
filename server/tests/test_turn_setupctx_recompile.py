"""Slice 3 (issue #329): skip recompile when setup is unchanged."""

from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any, Iterator
from unittest.mock import MagicMock, patch

from airunner_engine.contract_enums import LLMActionType
from airunner_engine.llm.managers.mixins.generation_workflow_support import (
    apply_workflow_request_setup,
)
from airunner_engine.llm.managers.mixins.workflow_building_mixin import (
    WorkflowBuildingMixin,
)
from airunner_engine.llm.managers.request_preparation import (
    WorkflowRequestSetup,
)
from airunner_engine.llm.workflow_manager import WorkflowManager

_SAVER = "airunner_engine.llm.workflow_manager.DatabaseCheckpointSaver"


def _tool(name: str) -> Any:
    """Return a minimal tool stub with a stable name."""
    return SimpleNamespace(name=name)


def _segments() -> Any:
    """Return fresh prompt segments with stable content."""
    return SimpleNamespace(
        segment_a=["a"], segment_b=["b"], segment_c=["c"],
    )


def _record_build(self: WorkflowManager) -> None:
    """Fake graph build: mark compiled so guards can engage."""
    self._compiled_workflow = MagicMock(name="compiled")


@contextmanager
def _counted_builds() -> Iterator[MagicMock]:
    """Patch DB saver + graph build; yield the build mock."""
    with patch(_SAVER):
        with patch.object(
            WorkflowBuildingMixin,
            "_build_and_compile_workflow",
            autospec=True,
            side_effect=_record_build,
        ) as mock_build:
            yield mock_build


def _make_manager() -> WorkflowManager:
    """Return a manager with a mock chat model (no DB/graph)."""
    return WorkflowManager(
        system_prompt="prompt",
        chat_model=MagicMock(),
        conversation_id=7,
    )


def _apply_turn(
    wm: WorkflowManager,
    tools: list[Any],
    prompt: str = "prompt",
) -> None:
    """Drive one turn through apply_workflow_request_setup."""
    owner = MagicMock()
    owner._workflow_manager = wm
    owner._tool_manager.get_tools_for_action.return_value = tools
    owner.get_system_prompt_with_context.return_value = prompt
    owner._build_base_prompt_segments.return_value = _segments()
    apply_workflow_request_setup(
        owner, LLMActionType.CHAT, prompt, False,
        WorkflowRequestSetup(),
    )


def test_identical_turns_do_zero_recompiles() -> None:
    """Two identical turns add no recompiles after construction."""
    with _counted_builds() as builds:
        wm = _make_manager()
        assert builds.call_count == 1
        _apply_turn(wm, [])
        _apply_turn(wm, [])
        assert builds.call_count == 1


def test_changed_tools_recompile_exactly_once() -> None:
    """A changed tool set costs one recompile; repeats cost zero."""
    with _counted_builds() as builds:
        wm = _make_manager()
        _apply_turn(wm, [])
        assert builds.call_count == 1
        _apply_turn(wm, [_tool("search")])
        assert builds.call_count == 2
        _apply_turn(wm, [_tool("search")])
        assert builds.call_count == 2


def test_changed_prompt_recompiles_once() -> None:
    """A changed prompt costs one recompile; repeats cost zero."""
    with _counted_builds() as builds:
        wm = _make_manager()
        _apply_turn(wm, [])
        _apply_turn(wm, [], prompt="prompt v2")
        assert builds.call_count == 2
        _apply_turn(wm, [], prompt="prompt v2")
        assert builds.call_count == 2


def test_segments_only_change_skips_rebuild() -> None:
    """Segment-only changes never trigger a recompile."""
    with _counted_builds() as builds:
        wm = _make_manager()
        _apply_turn(wm, [])
        assert builds.call_count == 1
        wm.update_prompt_segments(_segments())
        _apply_turn(wm, [])
        assert builds.call_count == 1


def test_tool_choice_change_rebuilds_once() -> None:
    """A changed tool_choice costs one recompile, then settles."""
    with _counted_builds() as builds:
        wm = _make_manager()
        assert builds.call_count == 1
        wm.update_tools([], tool_choice="any")
        assert builds.call_count == 2
        wm.update_tools([], tool_choice="any")
        assert builds.call_count == 2


def test_direct_mutation_without_rebuild_heals() -> None:
    """In-place tool edits still recompile on the next update."""
    with _counted_builds() as builds:
        wm = _make_manager()
        _apply_turn(wm, [])
        assert builds.call_count == 1
        wm._tools.append(_tool("sneaky"))
        wm.update_system_prompt("prompt")
        assert builds.call_count == 2


def test_direct_rebuild_refreshes_fingerprint() -> None:
    """A direct rebuild records state, so identical setup skips."""
    with _counted_builds() as builds:
        wm = _make_manager()
        wm._tools.append(_tool("capped"))
        wm._build_and_compile_workflow()
        assert builds.call_count == 2
        _apply_turn(wm, [_tool("capped")])
        assert builds.call_count == 2
