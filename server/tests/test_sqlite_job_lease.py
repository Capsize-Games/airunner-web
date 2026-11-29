"""Lease-heartbeat proofs for the in-DB job runner.

A handler that outlives a tiny lease must not be reclaimed
and executed twice while its heartbeat renews the lease; a
dead worker's job (claimed, then no heartbeat) must become
reclaimable once the lease really expires. Both run the
production ``claim_next``/``renew_lease``/``run_once`` code
against SQLite with shortened real-time leases.
"""

from __future__ import annotations

import functools
import pathlib
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager

import sqlalchemy as sa
from sqlite_substrate_helpers import engine_with, session_scope_on

from airunner_engine.database.models.background_job import (
    BackgroundJob,
)
from airunner_engine.tasks import (
    job_claim,
    job_progress,
    job_queue,
    job_runner,
)

_LONG = "tests.job_lease.long"
_OK = "tests.job_lease.ok"


def _scope_on(engine: sa.Engine) -> job_queue.Scope:
    """Return a zero-arg scope factory bound to *engine*."""
    return functools.partial(session_scope_on, engine)


def test_renew_lease_requires_owning_attempt() -> None:
    """Only the claiming attempt can extend its lease."""
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        job_id = job_queue.enqueue(scope, _OK)
        claimed = job_claim.claim_next(scope, lease_seconds=1)
        assert claimed is not None and claimed["job_id"] == job_id
        assert job_claim.renew_lease(scope, job_id, 99, 60) is False
        owner = claimed["attempts"]
        assert job_claim.renew_lease(scope, job_id, owner, 60) is True
        assert job_claim.claim_next(scope) is None


def test_stale_finish_cannot_clobber_new_owner() -> None:
    """A lease-losing worker's finish leaves the new owner alone."""
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        job_id = job_queue.enqueue(scope, _OK)
        first = job_claim.claim_next(scope, lease_seconds=1)
        assert first is not None
        _expire_lease(scope, job_id)
        second = job_claim.claim_next(scope, lease_seconds=300)
        assert second is not None and second["attempts"] == 2
        job_queue.finish(scope, job_id, "", first["attempts"])
        row = job_progress.read_job(scope, job_id)
        assert row is not None and row["status"] == "in_progress"


def _expire_lease(scope: job_queue.Scope, job_id: str) -> None:
    """Backdate one job's lease to simulate a dead worker."""
    import datetime

    past = job_queue.now_utc() - datetime.timedelta(seconds=1)
    with scope() as session:
        row = (
            session.query(BackgroundJob)
            .filter_by(job_id=job_id)
            .first()
        )
        assert row is not None
        row.leased_until = past


def test_dead_worker_job_reclaimed_after_real_expiry() -> None:
    """No heartbeat: a 1s lease really expires and reclaims."""
    calls: list = []
    job_runner.register_handler(_OK, lambda: calls.append(1))
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        job_id = job_queue.enqueue(scope, _OK)
        claimed = job_claim.claim_next(scope, lease_seconds=1)
        assert claimed is not None and claimed["job_id"] == job_id
        time.sleep(1.3)
        assert job_runner.run_once(scope, lease_seconds=30) is True
        assert calls == [1]
        row = job_progress.read_job(scope, job_id)
        assert row is not None and row["status"] == "complete"


def _blocking_handler(
    started: threading.Event, release: threading.Event,
    calls: list,
) -> None:
    """Record the call, then block until the test releases it."""
    calls.append(1)
    started.set()
    release.wait(timeout=15)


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


def _start_worker(scope: job_queue.Scope) -> threading.Thread:
    """Start one 1s-lease run_once worker thread."""
    worker = threading.Thread(
        target=lambda: job_runner.run_once(scope, 1),
    )
    worker.start()
    return worker


def test_heartbeat_prevents_double_execution(
    tmp_path: pathlib.Path,
) -> None:
    """A heartbeating handler outliving its lease runs once."""
    started, release = threading.Event(), threading.Event()
    calls: list = []
    handler = functools.partial(
        _blocking_handler, started, release, calls,
    )
    job_runner.register_handler(_LONG, handler)
    with _file_scope(tmp_path) as scope:
        job_id = job_queue.enqueue(scope, _LONG)
        worker = _start_worker(scope)
        try:
            assert started.wait(timeout=5)
            time.sleep(2.4)
            assert job_claim.claim_next(scope, 1) is None
            assert calls == [1]
        finally:
            release.set()
            worker.join(timeout=10)
        assert calls == [1]
        row = job_progress.read_job(scope, job_id)
        assert row is not None and row["status"] == "complete"
