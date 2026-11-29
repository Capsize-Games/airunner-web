"""Tests for extension-contributed Celery configuration.

Covers the phase-1 dependency inversion in plans/repo-separation.md: the
engine must get its product task wiring from extensions rather than
naming product modules itself.
"""

from __future__ import annotations

import sys
import types

import pytest

from airunner_engine.extensions import celery_contributions
from airunner_engine.extensions.config import ExtensionConfig
from airunner_engine.extensions import loader as loader_module


class _Sample(ExtensionConfig):
    """A stand-in extension that contributes Celery configuration."""

    name = "sample"
    package_name = "airunner_engine"

    def celery_task_modules(self) -> list[str]:
        return ["airunner_engine.tasks.rag_tasks", "nonexistent.module"]

    def celery_task_routes(self) -> dict:
        return {"airunner_engine.tasks.rag_tasks.*": {"queue": "sync"}}

    def celery_beat_schedule(self) -> dict:
        return {"sample-job": {"task": "x", "schedule": 60}}


class _Broken(ExtensionConfig):
    """An extension whose schedule cannot be built."""

    name = "broken"

    def celery_beat_schedule(self) -> dict:
        raise RuntimeError("boom")


@pytest.fixture
def loaded(monkeypatch):
    """Install given configs as the loaded extension set."""

    def _install(*configs: ExtensionConfig) -> None:
        loader = loader_module.ExtensionLoader()
        loader.configs = {c.name: c for c in configs}
        monkeypatch.setattr(loader, "load", lambda: loader.configs)
        monkeypatch.setattr(
            loader_module, "get_loader", lambda: loader
        )
        monkeypatch.setattr(
            celery_contributions, "get_loader", lambda: loader
        )

    return _install


# ---------------------------------------------------------------------
# ExtensionConfig.package
# ---------------------------------------------------------------------
def test_package_defaults_to_the_config_module_package():
    """An extension is located by where its config actually lives."""

    module = types.ModuleType("vendor_pkg.config")
    sys.modules["vendor_pkg.config"] = module
    try:

        class Vendored(ExtensionConfig):
            name = "vendored"

        Vendored.__module__ = "vendor_pkg.config"
        assert Vendored().package == "vendor_pkg"
    finally:
        del sys.modules["vendor_pkg.config"]


def test_package_name_overrides_the_derived_package():
    assert _Sample().package == "airunner_engine"


def test_module_path_uses_the_server_convention():
    assert (
        _Sample().module_path("routes")
        == "airunner_engine.server.routes"
    )


def test_autodiscovery_is_on_by_default():
    config = ExtensionConfig()
    assert config.autodiscover_routes
    assert config.autodiscover_models
    assert config.autodiscover_middleware


# ---------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------
def test_task_modules_drops_unimportable_entries(loaded, caplog):
    """A stale module is skipped and reported, not raised."""
    loaded(_Sample())
    with caplog.at_level("WARNING"):
        modules = celery_contributions.task_modules()
    assert modules == ["airunner_engine.tasks.rag_tasks"]
    assert "nonexistent.module" in caplog.text


def test_task_modules_deduplicates(loaded):
    """Two extensions naming the same module import it once."""

    class _Other(_Sample):
        name = "other"

    loaded(_Sample(), _Other())
    modules = celery_contributions.task_modules()
    assert modules == ["airunner_engine.tasks.rag_tasks"]


def test_task_routes_are_merged(loaded):
    loaded(_Sample())
    routes = celery_contributions.task_routes()
    assert routes == {
        "airunner_engine.tasks.rag_tasks.*": {"queue": "sync"}
    }


def test_beat_schedule_is_merged(loaded):
    loaded(_Sample())
    assert "sample-job" in celery_contributions.beat_schedule()


def test_a_broken_extension_cannot_take_beat_down(loaded, caplog):
    """One failing extension must not lose the others' schedules."""
    loaded(_Sample(), _Broken())
    with caplog.at_level("ERROR"):
        schedule = celery_contributions.beat_schedule()
    assert "sample-job" in schedule
    assert "broken" in caplog.text


def test_no_extensions_yields_empty_contributions(loaded):
    loaded()
    assert celery_contributions.task_modules() == []
    assert celery_contributions.task_routes() == {}
    assert celery_contributions.beat_schedule() == {}


# ---------------------------------------------------------------------
# The engine names no product
# ---------------------------------------------------------------------
def test_engine_celery_module_never_names_a_product():
    """celery_app.py must not reference any product module path.

    Product *naming* is covered repo-wide by
    ``scripts/check_layering.py``; this only asserts the structural
    rule, so that the test file itself does not have to spell a
    product name and trip that check.
    """
    from pathlib import Path

    import airunner_engine.tasks.celery_app as celery_app

    source = Path(celery_app.__file__).read_text(encoding="utf-8")
    assert "projects." not in source


def test_engine_task_list_holds_only_engine_modules(loaded):
    """With no extensions the include list is engine-only."""
    loaded()
    from airunner_engine.tasks.celery_app import _task_include_list

    assert all(
        m.startswith("airunner_engine.") for m in _task_include_list()
    )
