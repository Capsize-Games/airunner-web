"""In-DB job queue: enqueue, claim, finish, revoke, progress.

The storage half of the Local Node's Celery/Redis replacement
(S0 decision): one ``background_jobs`` table holds the queue,
the lease, the retry state and the client-visible progress.
Claiming is one conditional ``UPDATE`` whose ``rowcount``
decides the winner — atomic under SQLite's single writer and
under Postgres alike, with no ``SELECT ... FOR UPDATE``.

``enqueue`` mirrors ``send_task``; ``revoke`` mirrors
``control.revoke`` (pending never runs; running is flagged
and lands ``revoked``). Progress reads live in
``job_progress.py``, execution in ``job_runner.py``. Every
function takes a session-scope factory (tests bind a
throwaway engine; production uses ``default_scope``).
"""

from __future__ import annotations

import datetime
import json
import uuid
from collections.abc import Callable
from contextlib import AbstractContextManager

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from airunner_engine.database.models.background_job import (
    STATUS_COMPLETE,
    STATUS_ERROR,
    STATUS_IN_PROGRESS,
    STATUS_PENDING,
    STATUS_REVOKED,
    BackgroundJob,
)

Scope = Callable[[], AbstractContextManager[Session]]

LEASE_SECONDS = 300
RETRY_DELAY_SECONDS = 30


def default_scope() -> AbstractContextManager[Session]:
    """Return the production tenant session scope."""
    from airunner_engine.database.session import session_scope

    return session_scope()


def now_utc() -> datetime.datetime:
    """Return naive UTC now (the models' DateTime convention)."""
    return datetime.datetime.now(datetime.UTC).replace(
        tzinfo=None,
    )


def _check_jsonable(args: list, kwargs: dict) -> None:
    """Reject payloads the JSON columns cannot round-trip."""
    try:
        json.dumps([args, kwargs])
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Job payload is not JSON-safe: {exc}") from exc


def _existing_id(scope: Scope, idempotency_key: str) -> str | None:
    """Return the job id already holding *idempotency_key*."""
    with scope() as session:
        row = session.query(BackgroundJob.job_id).filter_by(
            idempotency_key=idempotency_key,
        ).first()
    return row[0] if row else None


def _insert_job(
    scope: Scope, job_id: str, name: str, args: list, kwargs: dict,
    tenant_key: str, idempotency_key: str | None,
    run_after: datetime.datetime | None, max_attempts: int,
) -> None:
    """Insert one pending job row."""
    with scope() as session:
        session.add(BackgroundJob(
            job_id=job_id, name=name, args=args, kwargs=kwargs,
            tenant_key=tenant_key, idempotency_key=idempotency_key,
            run_after=run_after, max_attempts=max_attempts,
        ))


def enqueue(
    scope: Scope, name: str, args: list | None = None,
    kwargs: dict | None = None, tenant_key: str = "",
    idempotency_key: str | None = None,
    run_after: datetime.datetime | None = None, max_attempts: int = 3,
) -> str:
    """Insert one pending job; return its public job id.

    A repeated *idempotency_key* returns the first job's id.
    """
    args, kwargs = list(args or []), dict(kwargs or {})
    _check_jsonable(args, kwargs)
    if idempotency_key is not None:
        existing = _existing_id(scope, idempotency_key)
        if existing is not None:
            return existing
    return _insert_fresh(
        scope, name, args, kwargs, tenant_key,
        idempotency_key, run_after, max_attempts,
    )


def _insert_fresh(
    scope: Scope, name: str, args: list, kwargs: dict,
    tenant_key: str, idempotency_key: str | None,
    run_after: datetime.datetime | None, max_attempts: int,
) -> str:
    """Insert a new job, resolving an idempotency race."""
    job_id = uuid.uuid4().hex
    try:
        _insert_job(
            scope, job_id, name, args, kwargs, tenant_key,
            idempotency_key, run_after, max_attempts,
        )
    except IntegrityError:
        raced = _existing_id(scope, idempotency_key or "")
        if raced is None:
            raise
        return raced
    return job_id


def _apply_finish(row: BackgroundJob, error: str) -> None:
    """Move one finished row to its next status in place."""
    row.leased_until = None
    if row.cancel_requested:
        row.status = STATUS_REVOKED
    elif error and row.attempts < row.max_attempts:
        row.status = STATUS_PENDING
        row.error = error
        delay = datetime.timedelta(seconds=RETRY_DELAY_SECONDS)
        row.run_after = now_utc() + delay
    elif error:
        row.status = STATUS_ERROR
        row.error = error
    else:
        row.status = STATUS_COMPLETE
        row.error = ""


def row_for(
    session: Session, job_id: str,
) -> BackgroundJob | None:
    """Return the job row for *job_id* within *session*."""
    query = session.query(BackgroundJob)
    return query.filter_by(job_id=job_id).first()


def finish(
    scope: Scope, job_id: str, error: str,
    attempts: int | None = None,
) -> None:
    """Persist the outcome of one executed job.

    When *attempts* is given, only the claiming attempt may
    finish the row: a worker that lost its lease (a newer
    attempt now owns the row) must not clobber the new owner.
    """
    with scope() as session:
        row = row_for(session, job_id)
        if row is None:
            return
        if attempts is not None and (
            row.attempts != attempts
            or row.status != STATUS_IN_PROGRESS
        ):
            return
        _apply_finish(row, error)


def revoke(scope: Scope, job_id: str) -> bool:
    """Revoke one job: pending dies now, running is flagged.

    Returns False for unknown or already-terminal jobs.
    """
    with scope() as session:
        row = row_for(session, job_id)
        if row is None or row.status in (
            STATUS_COMPLETE, STATUS_ERROR, STATUS_REVOKED,
        ):
            return False
        if row.status == STATUS_PENDING:
            row.status = STATUS_REVOKED
            row.leased_until = None
        else:
            row.cancel_requested = True
    return True


__all__ = [
    "LEASE_SECONDS",
    "Scope",
    "default_scope",
    "enqueue",
    "finish",
    "now_utc",
    "revoke",
    "row_for",
]
