"""Claim-contention and dispatch proofs for the job runner.

Split from ``test_sqlite_job_runner.py`` for the file-size
limit: the multi-thread single-winner claim on a WAL file
database, plus the dispatcher's backend selection (Celery
default; in-DB when ``AIRUNNER_TASK_RUNNER=inprocess``).
"""

from __future__ import annotations

import functools
import pathlib
import threading

import pytest
import sqlalchemy as sa
from sqlite_substrate_helpers import engine_with, session_scope_on

from airunner_engine.database.db.engine import (
    create_configured_engine,
)
from airunner_engine.database.models.background_job import (
    BackgroundJob,
)
from airunner_engine.tasks import (
    dispatch,
    job_claim,
    job_queue,
    job_runner,
)

_OK = "tests.job_runner.ok"


def _scope_on(engine: sa.Engine) -> job_queue.Scope:
    """Return a zero-arg scope factory bound to *engine*."""
    return functools.partial(session_scope_on, engine)


def _register_ok(calls: list) -> None:
    """Register a recording success handler under ``_OK``."""

    def _ok(*args: object, **kwargs: object) -> None:
        calls.append((args, kwargs))

    job_runner.register_handler(_OK, _ok)


def _claim_in_threads(scope: job_queue.Scope) -> list:
    """Claim concurrently from 4 threads; return all results."""
    results: list = []
    threads = [
        threading.Thread(
            target=lambda: results.append(
                job_claim.claim_next(scope),
            ),
        )
        for _ in range(4)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=10)
    return results


def test_claim_has_single_winner_across_threads(
    tmp_path: pathlib.Path,
) -> None:
    """Two threads, one file DB (WAL): exactly one claim wins."""
    engine = create_configured_engine(
        f"sqlite:///{tmp_path}/jobs.db",
    )
    try:
        BackgroundJob.__table__.create(engine)
        scope = _scope_on(engine)
        job_id = job_queue.enqueue(scope, _OK)
        winners = [
            r for r in _claim_in_threads(scope) if r is not None
        ]
        assert len(winners) == 1
        assert winners[0]["job_id"] == job_id
    finally:
        engine.dispose()


def test_dispatch_defaults_to_celery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without the env selector, dispatch stays on Celery."""
    monkeypatch.delenv("AIRUNNER_TASK_RUNNER", raising=False)
    assert dispatch.inprocess_enabled() is False


def test_dispatch_inprocess_roundtrip(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Inprocess dispatch: send -> list -> revoke, no broker."""
    monkeypatch.setenv("AIRUNNER_TASK_RUNNER", "inprocess")
    calls: list = []
    _register_ok(calls)
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        job_id = dispatch.send_task(
            _OK, args=[1], tenant_key="t9", scope=scope,
        )
        listed = dispatch.list_jobs(scope=scope)
        assert [j["job_id"] for j in listed] == [job_id]
        assert dispatch.revoke_task(job_id, scope=scope) is True
        row = dispatch.read_job(job_id, scope=scope)
        assert row is not None and row["status"] == "revoked"
        assert job_runner.run_once(scope) is False
        assert calls == []
