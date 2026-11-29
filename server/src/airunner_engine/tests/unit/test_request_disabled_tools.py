"""Per-request disabled tools narrow only the requesting chat."""

from __future__ import annotations

from types import SimpleNamespace
from typing import ClassVar
from unittest.mock import MagicMock

from airunner_engine.api.routes import llm_runtime as mod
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

    def get_tools_by_categories(
        self, categories, include_deferred=True
    ):
        wanted = set(categories)
        return [
            item for item in self.tools.values() if item.category in wanted
        ]

    def get_all_tools(self):
        return list(self.tools.values())


class _Owner(ToolFilterPlanMixin, _normalize.ToolFilterNormalizeMixin):
    ALWAYS_INCLUDE_CATEGORIES: ClassVar[set[str]] = set()

    def __init__(self, auto=None) -> None:
        self.logger = MagicMock()
        self._workflow_manager = object()
        self._tool_manager = _ToolManager(
            [
                SimpleNamespace(
                    name="generate_chat_image",
                    category=ToolCategory.IMAGE,
                ),
                SimpleNamespace(
                    name="generate_image",
                    category=ToolCategory.IMAGE,
                ),
                SimpleNamespace(
                    name="calculator", category=ToolCategory.MATH
                ),
            ]
        )
        self.supports_function_calling = True
        self._auto = auto

    def _disabled_tool_categories(self) -> set[str]:
        return set()

    def _auto_select_tool_categories(
        self, **kwargs
    ) -> tuple[list[str], str | None]:
        if self._auto is not None:
            return self._auto
        return ["math"], kwargs.get("force_tool")

    def _is_simple_greeting_prompt(self, prompt: str) -> bool:
        return True

    def _is_simple_no_tool_prompt(self, prompt: str) -> bool:
        return False


def _names(tools) -> list[str]:
    return [tool.name for tool in tools or []]


def test_categories_exclude_disabled_tools() -> None:
    owner = _Owner()
    plan = owner._build_tool_selection_plan(
        prompt="draw a cat",
        tool_categories=["image", "math"],
        disabled_tools=["generate_chat_image", "generate_image"],
    )

    assert _names(plan.filtered_tools) == ["calculator"]


def test_absent_disabled_tools_keep_all() -> None:
    owner = _Owner()
    plan = owner._build_tool_selection_plan(
        prompt="draw a cat",
        tool_categories=["image", "math"],
    )

    assert _names(plan.filtered_tools) == [
        "generate_chat_image", "generate_image", "calculator",
    ]


def test_forced_disabled_tool_is_dropped() -> None:
    owner = _Owner()
    plan = owner._build_tool_selection_plan(
        prompt="draw a cat",
        tool_categories=["image"],
        force_tool="generate_chat_image",
        disabled_tools=["generate_chat_image"],
    )

    assert plan.force_tool is None
    assert plan.tool_choice is None
    assert _names(plan.filtered_tools) == ["generate_image"]


def test_forged_disabled_names_are_harmless() -> None:
    owner = _Owner()
    plan = owner._build_tool_selection_plan(
        prompt="draw a cat",
        tool_categories=["image", "math"],
        disabled_tools=["not-a-tool", "", "  ", 7, None],
    )

    assert _names(plan.filtered_tools) == [
        "generate_chat_image", "generate_image", "calculator",
    ]


def test_auto_force_is_sanitized() -> None:
    owner = _Owner((["image"], "generate_chat_image"))
    plan = owner._build_tool_selection_plan(
        prompt="draw a cat",
        tool_categories=None,
        auto_select=True,
        disabled_tools=["generate_chat_image", "generate_image"],
    )

    assert plan.force_tool is None
    assert plan.tool_choice is None
    assert _names(plan.filtered_tools) == []


def test_auto_force_allowed_without_restriction() -> None:
    owner = _Owner((["image"], "generate_chat_image"))
    plan = owner._build_tool_selection_plan(
        prompt="draw a cat",
        tool_categories=None,
        auto_select=True,
    )

    assert plan.force_tool == "generate_chat_image"
    assert _names(plan.filtered_tools) == ["generate_chat_image"]


def test_all_tools_plan_excludes_disabled() -> None:
    owner = _Owner()
    plan = owner._build_tool_selection_plan(
        prompt="anything",
        tool_categories=None,
        disabled_tools=["generate_image"],
    )

    assert _names(plan.filtered_tools) == [
        "generate_chat_image", "calculator",
    ]


def test_empty_plan_drops_disabled_force() -> None:
    owner = _Owner()
    plan = owner._build_tool_selection_plan(
        prompt="hi",
        tool_categories=[],
        force_tool="generate_chat_image",
        disabled_tools=["generate_chat_image"],
    )

    assert plan.force_tool is None
    assert _names(plan.filtered_tools) == []


def _rebind_owner(
    image_tools: list[SimpleNamespace], disabled: list[str] | None
) -> MagicMock:
    """Return a mock execution owner with one category fetch queued."""
    owner = MagicMock()
    owner._tools = []
    owner._tool_manager.get_tools_by_categories.side_effect = [
        image_tools,
        [],
    ]
    owner.llm_request = (
        SimpleNamespace(disabled_tools=disabled)
        if disabled is not None
        else None
    )
    return owner


def _rebind_image(owner: MagicMock) -> list[str]:
    from airunner_engine.llm.managers.mixins.tool_execution_mixin import (
        ToolExecutionMixin,
    )

    ToolExecutionMixin._rebind_for_category(owner, ToolCategory.IMAGE)
    return [tool.name for tool in owner._tools]


def test_rebind_excludes_disabled_tools() -> None:
    owner = _rebind_owner(
        [
            SimpleNamespace(name="generate_chat_image"),
            SimpleNamespace(name="generate_image"),
        ],
        ["generate_image"],
    )

    assert _rebind_image(owner) == ["generate_chat_image"]


def test_rebind_without_request_state_keeps_tools() -> None:
    owner = _rebind_owner(
        [SimpleNamespace(name="generate_image")], None
    )

    assert _rebind_image(owner) == ["generate_image"]


def test_envelope_carries_disabled_tools() -> None:
    env = mod.websocket_envelope({
        "message": "hi",
        "disabled_tools": ["generate_image", "", None, " generate_image "],
    })

    assert env.payload["metadata"]["disabled_tools"] == ["generate_image"]


def test_envelope_omits_disabled_tools_by_default() -> None:
    env = mod.websocket_envelope({"message": "hi"})

    assert "disabled_tools" not in env.payload["metadata"]


def test_exclude_helpers_keep_order_and_copy() -> None:
    tools = [
        SimpleNamespace(name="generate_image"),
        SimpleNamespace(name="calculator"),
    ]

    kept = _normalize.exclude_disabled_tools(
        tools, ["generate_image"]
    )

    assert [tool.name for tool in kept] == ["calculator"]
    assert len(tools) == 2
    assert _normalize.normalize_disabled_tools("nope") == frozenset()
    assert _normalize.normalize_disabled_tools(None) == frozenset()
