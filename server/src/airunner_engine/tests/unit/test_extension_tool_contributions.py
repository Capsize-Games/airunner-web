"""Tests for extension-contributed tool registration, classification
and defaulting.

Covers the phase-1 dependency inversion in plans/repo-separation.md
(issue #248): the engine must get its product tool wiring from
extensions rather than naming product modules or tool names itself.
"""

from __future__ import annotations

import pytest

from airunner_engine.extensions import tool_contributions
from airunner_engine.extensions.config import ExtensionConfig
from airunner_engine.extensions import loader as loader_module


class _Sample(ExtensionConfig):
    """A stand-in extension contributing tool config."""

    name = "sample"

    def tool_modules(self) -> list[str]:
        return ["airunner_engine.tasks.rag_tasks"]

    def tool_category_overrides(self) -> dict[str, str]:
        return {"sample_tool": "code"}

    def code_mode_tool_names(self) -> frozenset[str]:
        return frozenset({"sample_tool"})

    def inject_missing_tool_kwarg(
        self, kwargs, accepted_kwargs, accepts_var_kwargs, sig, agent
    ) -> None:
        if "widget" in kwargs:
            return
        if "widget" in accepted_kwargs:
            kwargs["widget"] = "sample-default"

    def tool_mutation_class(self, name):
        return "read_only" if name == "sample_tool" else None


class _Broken(ExtensionConfig):
    """An extension whose hooks raise."""

    name = "broken"

    def tool_category_overrides(self) -> dict[str, str]:
        raise RuntimeError("boom")

    def code_mode_tool_names(self) -> frozenset[str]:
        raise RuntimeError("boom")

    def inject_missing_tool_kwarg(self, *args, **kwargs) -> None:
        raise RuntimeError("boom")

    def tool_mutation_class(self, name):
        raise RuntimeError("boom")


@pytest.fixture
def loaded(monkeypatch):
    """Install given configs as the loaded extension set."""

    def _install(*configs: ExtensionConfig) -> None:
        loader = loader_module.ExtensionLoader()
        loader.configs = {c.name: c for c in configs}
        monkeypatch.setattr(loader, "load", lambda: loader.configs)
        monkeypatch.setattr(
            tool_contributions, "get_loader", lambda: loader
        )

    return _install


def test_tool_modules_returns_the_contributed_list(loaded):
    loaded(_Sample())
    assert tool_contributions.tool_modules() == [
        "airunner_engine.tasks.rag_tasks"
    ]


def test_tool_modules_deduplicates(loaded):
    class _Other(_Sample):
        name = "other"

    loaded(_Sample(), _Other())
    assert tool_contributions.tool_modules() == [
        "airunner_engine.tasks.rag_tasks"
    ]


def test_tool_category_falls_through_extensions(loaded):
    loaded(_Sample())
    assert tool_contributions.tool_category("sample_tool") == "code"
    assert tool_contributions.tool_category("unknown_tool") is None


def test_tool_category_survives_a_broken_extension(loaded, caplog):
    loaded(_Broken(), _Sample())
    with caplog.at_level("ERROR"):
        category = tool_contributions.tool_category("sample_tool")
    assert category == "code"
    assert "broken" in caplog.text


def test_is_code_mode_tool(loaded):
    loaded(_Sample())
    assert tool_contributions.is_code_mode_tool("sample_tool")
    assert not tool_contributions.is_code_mode_tool("other_tool")


def test_is_code_mode_tool_survives_a_broken_extension(loaded, caplog):
    loaded(_Broken(), _Sample())
    with caplog.at_level("ERROR"):
        result = tool_contributions.is_code_mode_tool("sample_tool")
    assert result is True


def test_inject_missing_tool_kwarg_fills_the_gap(loaded):
    loaded(_Sample())
    kwargs: dict = {}
    tool_contributions.inject_missing_tool_kwarg(
        kwargs, frozenset({"widget"}), False, None, None,
    )
    assert kwargs == {"widget": "sample-default"}


def test_inject_missing_tool_kwarg_respects_existing_value(loaded):
    loaded(_Sample())
    kwargs = {"widget": "caller-supplied"}
    tool_contributions.inject_missing_tool_kwarg(
        kwargs, frozenset({"widget"}), False, None, None,
    )
    assert kwargs == {"widget": "caller-supplied"}


def test_inject_missing_tool_kwarg_survives_a_broken_extension(
    loaded, caplog
):
    loaded(_Broken(), _Sample())
    kwargs: dict = {}
    with caplog.at_level("ERROR"):
        tool_contributions.inject_missing_tool_kwarg(
            kwargs, frozenset({"widget"}), False, None, None,
        )
    assert kwargs == {"widget": "sample-default"}
    assert "broken" in caplog.text


def test_tool_mutation_class_falls_through_extensions(loaded):
    loaded(_Sample())
    assert tool_contributions.tool_mutation_class("sample_tool") == (
        "read_only"
    )
    assert tool_contributions.tool_mutation_class("unknown_tool") is None


def test_tool_mutation_class_survives_a_broken_extension(loaded, caplog):
    loaded(_Broken(), _Sample())
    with caplog.at_level("ERROR"):
        result = tool_contributions.tool_mutation_class("sample_tool")
    assert result == "read_only"
    assert "broken" in caplog.text


def test_no_extensions_yields_empty_contributions(loaded):
    loaded()
    assert tool_contributions.tool_modules() == []
    assert tool_contributions.tool_category("anything") is None
    assert not tool_contributions.is_code_mode_tool("anything")
    assert tool_contributions.tool_mutation_class("anything") is None
    kwargs: dict = {}
    tool_contributions.inject_missing_tool_kwarg(
        kwargs, frozenset(), False, None, None,
    )
    assert kwargs == {}


# ---------------------------------------------------------------------
# The engine names no product
# ---------------------------------------------------------------------
def test_engine_tool_files_never_name_a_product():
    """Three of the four files this issue touched must not name a
    product at all. ``tool_registry.py`` is excluded: its bottom-of-
    file eager import builds a dotted path from the generic
    ``AIRUNNER_PROJECT`` env var rather than a literal product name —
    a pre-existing mechanism this issue did not touch, tracked
    separately in issue #267. Asserting against a
    literal product name here would itself trip the layering
    ratchet's naming rule, which is a stronger check than this test
    needs.
    """
    import importlib
    from pathlib import Path

    module_names = [
        "airunner_engine.llm.tool_manager",
        "airunner_engine.llm.managers.mixins."
        "tool_classification_mixin.constants",
        "airunner_engine.llm.managers.mixins."
        "node_post_tool_instructions_helper",
    ]
    for name in module_names:
        module = importlib.import_module(name)
        source = Path(module.__file__).read_text(encoding="utf-8")
        assert "projects." not in source
