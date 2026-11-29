"""Client force-tool choices cannot re-enable disabled categories."""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock

from airunner_engine.llm.core.tool_registry import ToolCategory
from airunner_engine.llm.managers.mixins.tool_filtering_mixin import (
    _normalize,
)
from airunner_engine.llm.managers.mixins.tool_filtering_mixin._plan import (
    ToolFilterPlanMixin,
)


class _ToolManager:
    def __init__(self, tools: list[SimpleNamespace]) -> None:
        self.tools = {item.name: item for item in tools}

    def _get_tool_by_name(self, name: str):
        return self.tools.get(name)

    def get_tools_by_categories(self, categories, include_deferred=True):
        wanted = set(categories)
        return [
            item for item in self.tools.values() if item.category in wanted
        ]


class _Owner(ToolFilterPlanMixin, _normalize.ToolFilterNormalizeMixin):
    ALWAYS_INCLUDE_CATEGORIES = set()

    def __init__(self, disabled: set[str]) -> None:
        self.logger = MagicMock()
        self._workflow_manager = object()
        self._tool_manager = _ToolManager(
            [
                SimpleNamespace(
                    name="run_joeos_queen_mission",
                    category=ToolCategory.SYSTEM,
                ),
                SimpleNamespace(name="calculator", category=ToolCategory.MATH),
            ]
        )
        self.supports_function_calling = True
        self.disabled = disabled

    def _disabled_tool_categories(self) -> set[str]:
        return self.disabled

    def _auto_select_tool_categories(
        self, **kwargs
    ) -> tuple[list[str], str | None]:
        return ["system"], kwargs.get("force_tool")


def test_client_force_cannot_bypass_disabled_system_category() -> None:
    owner = _Owner({"system"})
    plan = owner._build_tool_selection_plan(
        prompt="run the home mission",
        tool_categories=["math"],
        force_tool="run_joeos_queen_mission",
    )

    assert plan.force_tool is None
    assert plan.tool_choice is None
    assert [tool.name for tool in plan.filtered_tools or []] == ["calculator"]


def test_enabled_category_allows_explicit_force() -> None:
    owner = _Owner(set())
    plan = owner._build_tool_selection_plan(
        prompt="run the home mission",
        tool_categories=["math"],
        force_tool="run_joeos_queen_mission",
    )

    assert plan.force_tool == "run_joeos_queen_mission"
    assert plan.tool_choice["function"]["name"] == "run_joeos_queen_mission"
    assert [tool.name for tool in plan.filtered_tools or []] == [
        "calculator",
        "run_joeos_queen_mission",
    ]


def test_unknown_client_force_is_dropped() -> None:
    owner = _Owner(set())
    plan = owner._build_tool_selection_plan(
        prompt="please calculate this value",
        tool_categories=["math"],
        force_tool="not-a-registered-tool",
    )

    assert plan.force_tool is None
    assert plan.tool_choice is None


def test_auto_selection_cannot_reintroduce_disabled_client_force() -> None:
    owner = _Owner({"system"})
    plan = owner._build_tool_selection_plan(
        prompt="run the home mission",
        tool_categories=None,
        force_tool="run_joeos_queen_mission",
        auto_select=True,
    )

    assert plan.force_tool is None
    assert plan.tool_choice is None
