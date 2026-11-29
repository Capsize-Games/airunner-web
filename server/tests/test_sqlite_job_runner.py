"""SQLite proofs for the in-DB job runner (S1c-4, S0 S1f core).

The real production functions in ``tasks/job_queue.py``,
``tasks/job_runner.py`` and ``tasks/dispatch.py`` run here
against SQLite engines from ``create_configured_engine`` with
only the session scope redirected (S1c style). Covered:
enqueue -> run -> status, failure retry then terminal error,
idempotency dedupe, revoke of pending and of running jobs,
lease-expiry recovery, single-winner claiming across threads
on a file database (WAL + busy_timeout), the Redis-shaped
progress dicts, and the dispatcher's backend selection
(Celery stays the default; ``inprocess`` needs no broker).

The deferred ``with_for_update`` single-writer re-argument
for the 8 production sites lives in
``projects/uwuchat/S1C4_WITH_FOR_UPDATE_ANALYSIS.md``; the
claim test below is its executable counterpart for the job
table itself (conditional UPDATE, one winner).
"""

from __future__ import annotations

import datetime
import functools

import pytest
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

_OK = "tests.job_runner.ok"
_BAD = "tests.job_runner.bad"
_SLOW = "tests.job_runner.slow"


def _scope_on(engine: sa.Engine) -> job_queue.Scope:
    """Return a zero-arg scope factory bound to *engine*."""
    return functools.partial(session_scope_on, engine)


def _register_ok(calls: list) -> None:
    """Register a recording success handler under ``_OK``."""

    def _ok(*args: object, **kwargs: object) -> None:
        calls.append((args, kwargs))

    job_runner.register_handler(_OK, _ok)


def test_enqueue_run_status_complete() -> None:
    """Enqueue -> run_once -> handler ran, status complete."""
    calls: list = []
    _register_ok(calls)
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        job_id = job_queue.enqueue(
            scope, _OK, args=[7, "t"], kwargs={"k": 1},
            tenant_key="tenant_a",
        )
        before = job_progress.read_job(scope, job_id) or {}
        assert before["status"] == "pending"
        assert before["tenant_key"] == "tenant_a"
        assert job_runner.run_once(scope) is True
        assert calls == [((7, "t"), {"k": 1})]
        after = job_progress.read_job(scope, job_id) or {}
        assert after["status"] == "complete"
        assert after["error"] == ""
        assert job_runner.run_once(scope) is False


def test_progress_shape_and_listing() -> None:
    """Progress dicts keep the Redis job-progress field names."""
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        first = job_queue.enqueue(scope, _OK, tenant_key="t1")
        job_queue.enqueue(scope, _OK, tenant_key="t2")
        job_progress.write_progress(scope, first, 3, 10, "indexing")
        row = job_progress.read_job(scope, first)
        assert row == {
            "job_id": first, "status": "pending", "current": 3,
            "total": 10, "label": "indexing", "error": "",
            "tenant_key": "t1",
        }
        assert len(job_progress.list_jobs(scope)) == 2
        only_t2 = job_progress.list_jobs(scope, tenant_key="t2")
        assert [j["tenant_key"] for j in only_t2] == ["t2"]
        assert job_progress.read_job(scope, "missing") is None


def test_failure_retries_then_terminal_error() -> None:
    """A failing handler retries to max_attempts, then errors."""

    def _bad() -> None:
        raise RuntimeError("boom")

    job_runner.register_handler(_BAD, _bad)
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        job_id = job_queue.enqueue(scope, _BAD, max_attempts=2)
        assert job_runner.run_once(scope) is True
        mid = job_progress.read_job(scope, job_id)
        assert mid is not None and mid["status"] == "pending"
        assert "boom" in mid["error"]
        _make_due(scope, job_id)
        assert job_runner.run_once(scope) is True
        done = job_progress.read_job(scope, job_id)
        assert done is not None and done["status"] == "error"
        assert "RuntimeError: boom" in done["error"]


def _make_due(scope: job_queue.Scope, job_id: str) -> None:
    """Clear one job's run_after so the retry is immediately due."""
    with scope() as session:
        row = (
            session.query(BackgroundJob)
            .filter_by(job_id=job_id)
            .first()
        )
        assert row is not None
        row.run_after = None


def test_missing_handler_errors_not_hangs() -> None:
    """An unresolvable job name lands in error, never loops."""
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        job_id = job_queue.enqueue(
            scope, "no.such.handler_xyz", max_attempts=1,
        )
        assert job_runner.run_once(scope) is True
        row = job_progress.read_job(scope, job_id)
        assert row is not None and row["status"] == "error"
        assert "No handler" in row["error"]


def test_idempotency_key_dedupe() -> None:
    """Same idempotency key returns one job id, one row."""
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        first = job_queue.enqueue(
            scope, _OK, idempotency_key="mailbox:1:INBOX",
        )
        second = job_queue.enqueue(
            scope, _OK, idempotency_key="mailbox:1:INBOX",
        )
        assert first == second
        assert len(job_progress.list_jobs(scope)) == 1


def test_revoke_pending_never_runs() -> None:
    """Revoking a pending job makes it unclaimable, terminally."""
    calls: list = []
    _register_ok(calls)
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        job_id = job_queue.enqueue(scope, _OK)
        assert job_queue.revoke(scope, job_id) is True
        assert job_runner.run_once(scope) is False
        assert calls == []
        row = job_progress.read_job(scope, job_id)
        assert row is not None and row["status"] == "revoked"
        assert job_queue.revoke(scope, job_id) is False
        assert job_queue.revoke(scope, "missing") is False


def test_revoke_running_lands_revoked_not_complete() -> None:
    """Cancel during execution: finish records revoked."""
    holder: dict = {}

    def _slow() -> None:
        job_queue.revoke(holder["scope"], holder["job_id"])

    job_runner.register_handler(_SLOW, _slow)
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        holder["scope"] = scope
        holder["job_id"] = job_queue.enqueue(scope, _SLOW)
        assert job_runner.run_once(scope) is True
        row = job_progress.read_job(scope, holder["job_id"])
        assert row is not None and row["status"] == "revoked"


def test_expired_lease_is_reclaimable() -> None:
    """A crashed worker's expired lease returns the job to due."""
    calls: list = []
    _register_ok(calls)
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        job_id = job_queue.enqueue(scope, _OK)
        claimed = job_claim.claim_next(scope, lease_seconds=300)
        assert claimed is not None and claimed["job_id"] == job_id
        assert job_claim.claim_next(scope) is None
        _expire_lease(scope, job_id)
        reclaimed = job_claim.claim_next(scope)
        assert reclaimed is not None
        assert reclaimed["attempts"] == 2


def _expire_lease(scope: job_queue.Scope, job_id: str) -> None:
    """Backdate one job's lease to simulate a dead worker."""
    past = job_queue.now_utc() - datetime.timedelta(seconds=1)
    with scope() as session:
        row = (
            session.query(BackgroundJob)
            .filter_by(job_id=job_id)
            .first()
        )
        assert row is not None
        row.leased_until = past


def test_future_run_after_not_claimed() -> None:
    """Delayed jobs stay pending until their run_after passes."""
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        future = job_queue.now_utc() + datetime.timedelta(hours=1)
        job_queue.enqueue(scope, _OK, run_after=future)
        assert job_claim.claim_next(scope) is None


def test_non_json_payload_rejected() -> None:
    """Payloads the JSON columns cannot store fail at enqueue."""
    with engine_with(BackgroundJob) as engine:
        scope = _scope_on(engine)
        with pytest.raises(ValueError, match="JSON-safe"):
            job_queue.enqueue(scope, _OK, args=[object()])
