"""Tests for extension-contributed background tasks.

Covers plans/repo-separation.md phase 1 (issue #251): the engine's
lifespan() must not import a product's background tasks (WS
forwarders, gateway connections) by literal path.
"""

from __future__ import annotations

import asyncio

import pytest

from airunner_engine.extensions import lifecycle_contributions
from airunner_engine.extensions.config import ExtensionConfig
from airunner_engine.extensions import loader as loader_module


class _FakeTask:
    """A stand-in for asyncio.Task that just records cancellation."""

    def __init__(self) -> None:
        self.cancelled_flag = False

    def cancel(self) -> None:
        self.cancelled_flag = True


class _Sample(ExtensionConfig):
    """A stand-in extension with background tasks."""

    name = "sample"

    def __init__(self) -> None:
        self.stopped_with: list | None = None

    def start_background_tasks(self) -> list:
        return [_FakeTask(), _FakeTask()]

    async def stop_background_tasks(self, tasks: list) -> None:
        self.stopped_with = tasks
        for task in tasks:
            task.cancel()


class _Quiet(ExtensionConfig):
    """A stand-in extension with nothing to start."""

    name = "quiet"


class _Broken(ExtensionConfig):
    """An extension whose hooks raise."""

    name = "broken"

    def start_background_tasks(self) -> list:
        raise RuntimeError("boom")

    async def stop_background_tasks(self, tasks: list) -> None:
        raise RuntimeError("boom")


@pytest.fixture
def loaded(monkeypatch):
    """Install given configs as the loaded extension set."""

    def _install(*configs: ExtensionConfig) -> None:
        loader = loader_module.ExtensionLoader()
        loader.configs = {c.name: c for c in configs}
        monkeypatch.setattr(loader, "load", lambda: loader.configs)
        monkeypatch.setattr(
            lifecycle_contributions, "get_loader", lambda: loader
        )

    return _install


def test_start_background_tasks_keys_by_extension_name(loaded):
    sample = _Sample()
    loaded(sample, _Quiet())
    started = lifecycle_contributions.start_background_tasks()
    assert set(started) == {"sample"}
    assert len(started["sample"]) == 2


def test_start_background_tasks_survives_a_broken_extension(
    loaded, caplog
):
    sample = _Sample()
    loaded(_Broken(), sample)
    with caplog.at_level("ERROR"):
        started = lifecycle_contributions.start_background_tasks()
    assert set(started) == {"sample"}
    assert "broken" in caplog.text


@pytest.mark.asyncio
async def test_stop_background_tasks_hands_back_only_its_own(loaded):
    sample = _Sample()
    quiet = _Quiet()
    loaded(sample, quiet)
    started = lifecycle_contributions.start_background_tasks()
    await lifecycle_contributions.stop_background_tasks(started)
    assert sample.stopped_with == started["sample"]
    assert all(t.cancelled_flag for t in sample.stopped_with)


@pytest.mark.asyncio
async def test_stop_background_tasks_survives_a_broken_extension(
    loaded, caplog
):
    sample = _Sample()
    loaded(_Broken(), sample)
    started = lifecycle_contributions.start_background_tasks()
    with caplog.at_level("ERROR"):
        await lifecycle_contributions.stop_background_tasks(started)
    assert sample.stopped_with == started["sample"]
    assert "broken" in caplog.text


@pytest.mark.asyncio
async def test_no_extensions_yields_empty_contributions(loaded):
    loaded()
    assert lifecycle_contributions.start_background_tasks() == {}
    await lifecycle_contributions.stop_background_tasks({})  # no raise


# ---------------------------------------------------------------------
# The engine names no product
# ---------------------------------------------------------------------
def test_server_module_never_names_a_product():
    from pathlib import Path

    import airunner_engine.api.server as server

    source = Path(server.__file__).read_text(encoding="utf-8")
    assert "projects." not in source
