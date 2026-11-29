"""Lifecycle gating proofs for the in-process job runner.

Hosted default (no ``AIRUNNER_TASK_RUNNER``): startup must
not create a runner. In-process mode: startup drains real
queued jobs on its thread and shutdown joins it. Runs the
production ``job_runner_lifecycle`` functions (the exact
calls ``api/server.lifespan`` makes) against SQLite.
"""

from __future__ import annotations

import functools
import pathlib
import time
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
import sqlalchemy as sa
from fastapi import FastAPI
from sqlite_substrate_helpers import session_scope_on

from airunner_engine.api.job_runner_lifecycle import (
    start_job_runner,
    stop_job_runner,
)
from airunner_engine.database.models.background_job import (
    BackgroundJob,
)
from airunner_engine.tasks import job_progress, job_queue, job_runner

_OK = "tests.job_lifecycle.ok"


def _scope_on(engine: sa.Engine) -> job_queue.Scope:
    """Return a zero-arg scope factory bound to *engine*."""
    return functools.partial(session_scope_on, engine)


def test_hosted_default_starts_no_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without the env selector, no runner and no thread."""
    monkeypatch.delenv("AIRUNNER_TASK_RUNNER", raising=False)
    app = FastAPI()
    assert start_job_runner(app) is None
    assert getattr(app.state, "job_runner", None) is None
    stop_job_runner(app)


@contextmanager
def _file_scope(
    tmp_path: pathlib.Path,
) -> Iterator[job_queue.Scope]:
    """Yield a scope on a file DB (multi-thread safe, WAL)."""
    from airunner_engine.database.db.engine import (
        create_configured_engine,
    )

    engine = create_configured_engine(
        f"sqlite:///{tmp_path}/jobs.db",
    )
    try:
        BackgroundJob.__table__.create(engine)
        yield _scope_on(engine)
    finally:
        engine.dispose()


def _wait_called(calls: list) -> None:
    """Poll until the handler ran (10s budget)."""
    deadline = time.time() + 10
    while time.time() < deadline and not calls:
        time.sleep(0.05)


def test_inprocess_runner_drains_and_stops(
    monkeypatch: pytest.MonkeyPatch, tmp_path: pathlib.Path,
) -> None:
    """In-process startup executes a queued job, then joins."""
    monkeypatch.setenv("AIRUNNER_TASK_RUNNER", "inprocess")
    calls: list = []
    job_runner.register_handler(_OK, lambda: calls.append(1))
    with _file_scope(tmp_path) as scope:
        job_id = job_queue.enqueue(scope, _OK)
        app = FastAPI()
        runner = start_job_runner(app, scope=scope)
        assert runner is not None and runner.is_running()
        _wait_called(calls)
        assert calls == [1]
        row = job_progress.read_job(scope, job_id)
        assert row is not None and row["status"] == "complete"
        stop_job_runner(app)
        assert runner.is_running() is False
        assert app.state.job_runner is None
