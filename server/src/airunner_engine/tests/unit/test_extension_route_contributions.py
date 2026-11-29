"""Tests for extension-contributed routes, RPC modules and guards.

Covers plans/repo-separation.md phase 1: eb02b05e1 (route_specs,
register_route_guards) and issue #250 (rpc_modules, added here since
no test file existed for this module yet).
"""

from __future__ import annotations

import pytest

from airunner_engine.extensions import route_contributions
from airunner_engine.extensions.config import ExtensionConfig
from airunner_engine.extensions import loader as loader_module


class _Sample(ExtensionConfig):
    """A stand-in extension contributing routes."""

    name = "sample"
    guard_calls = 0

    def route_specs(self) -> list[tuple]:
        return [("sample_route", "sample.module", {}, [])]

    def rpc_modules(self) -> list[str]:
        return [
            "airunner_engine.tasks.rag_tasks",
            "airunner_engine.tasks.rag_tasks",  # duplicate on purpose
        ]

    def register_route_guards(self) -> None:
        _Sample.guard_calls += 1


class _Broken(ExtensionConfig):
    """An extension whose hooks raise."""

    name = "broken"

    def route_specs(self) -> list[tuple]:
        raise RuntimeError("boom")

    def rpc_modules(self) -> list[str]:
        raise RuntimeError("boom")

    def register_route_guards(self) -> None:
        raise RuntimeError("boom")


@pytest.fixture
def loaded(monkeypatch):
    """Install given configs as the loaded extension set."""

    def _install(*configs: ExtensionConfig) -> None:
        _Sample.guard_calls = 0
        loader = loader_module.ExtensionLoader()
        loader.configs = {c.name: c for c in configs}
        monkeypatch.setattr(loader, "load", lambda: loader.configs)
        monkeypatch.setattr(
            route_contributions, "get_loader", lambda: loader
        )

    return _install


def test_route_specs_are_collected(loaded):
    loaded(_Sample())
    assert route_contributions.route_specs() == [
        ("sample_route", "sample.module", {}, [])
    ]


def test_route_specs_survives_a_broken_extension(loaded, caplog):
    loaded(_Broken(), _Sample())
    with caplog.at_level("ERROR"):
        specs = route_contributions.route_specs()
    assert specs == [("sample_route", "sample.module", {}, [])]
    assert "broken" in caplog.text


def test_rpc_modules_deduplicates(loaded):
    loaded(_Sample())
    assert route_contributions.rpc_modules() == [
        "airunner_engine.tasks.rag_tasks"
    ]


def test_rpc_modules_survives_a_broken_extension(loaded, caplog):
    loaded(_Broken(), _Sample())
    with caplog.at_level("ERROR"):
        modules = route_contributions.rpc_modules()
    assert modules == ["airunner_engine.tasks.rag_tasks"]
    assert "broken" in caplog.text


def test_register_route_guards_calls_every_extension(loaded):
    loaded(_Sample())
    route_contributions.register_route_guards()
    assert _Sample.guard_calls == 1


def test_register_route_guards_survives_a_broken_extension(
    loaded, caplog
):
    loaded(_Broken(), _Sample())
    with caplog.at_level("ERROR"):
        route_contributions.register_route_guards()
    assert _Sample.guard_calls == 1
    assert "broken" in caplog.text


def test_no_extensions_yields_empty_contributions(loaded):
    loaded()
    assert route_contributions.route_specs() == []
    assert route_contributions.rpc_modules() == []
    route_contributions.register_route_guards()  # must not raise
