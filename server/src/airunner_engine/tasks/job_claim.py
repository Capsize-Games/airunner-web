"""Atomic claiming of due background jobs.

A job is due when it is pending past its ``run_after``, or
in-progress with an expired lease (its worker died). Claiming
is one conditional ``UPDATE`` guarded by that same due
predicate; ``rowcount`` decides the single winner. That is
atomic under SQLite's one-writer lock (WAL + busy_timeout)
and under Postgres, with no ``SELECT ... FOR UPDATE``. The
read-then-write form would not have that guarantee because
two workers could observe the same due job before either
commits its claim.
"""

from __future__ import annotations

import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from airunner_engine.database.models.background_job import (
    STATUS_IN_PROGRESS,
    STATUS_PENDING,
    BackgroundJob,
)
from airunner_engine.tasks.job_queue import (
    LEASE_SECONDS,
    Scope,
    now_utc,
)


def _due_condition(now: datetime.datetime) -> sa.ColumnElement:
    """Return the claimable-row predicate at *now*."""
    pending_due = sa.and_(
        BackgroundJob.status == STATUS_PENDING,
        sa.or_(
            BackgroundJob.run_after.is_(None),
            BackgroundJob.run_after <= now,
        ),
    )
    lease_expired = sa.and_(
        BackgroundJob.status == STATUS_IN_PROGRESS,
        BackgroundJob.leased_until.is_not(None),
        BackgroundJob.leased_until < now,
    )
    return sa.and_(
        BackgroundJob.deleted.is_(False),
        BackgroundJob.cancel_requested.is_(False),
        sa.or_(pending_due, lease_expired),
    )


def _claim_one(
    session: Session, row_id: int, now: datetime.datetime,
    lease_seconds: int,
) -> bool:
    """Atomically lease row *row_id*; True iff this caller won."""
    leased_until = now + datetime.timedelta(seconds=lease_seconds)
    result = session.execute(
        sa.update(BackgroundJob)
        .where(BackgroundJob.id == row_id, _due_condition(now))
        .values(
            status=STATUS_IN_PROGRESS,
            leased_until=leased_until,
            attempts=BackgroundJob.attempts + 1,
        )
    )
    session.commit()
    return bool(result.rowcount)


def _payload(row: BackgroundJob) -> dict[str, Any]:
    """Return the detached execution payload for one job row."""
    return {
        "job_id": row.job_id,
        "name": row.name,
        "args": list(row.args or []),
        "kwargs": dict(row.kwargs or {}),
        "tenant_key": row.tenant_key,
        "attempts": row.attempts,
        "max_attempts": row.max_attempts,
    }


def renew_lease(
    scope: Scope, job_id: str, attempts: int,
    lease_seconds: int = LEASE_SECONDS,
) -> bool:
    """Extend one owned lease; False when ownership was lost.

    The conditional ``UPDATE`` matches only while the row is
    still ``in_progress`` under the claiming attempt number,
    so a worker whose lease already expired and was reclaimed
    (attempts bumped by the new owner) cannot resurrect it.
    """
    leased_until = now_utc() + datetime.timedelta(
        seconds=lease_seconds,
    )
    with scope() as session:
        result = session.execute(
            sa.update(BackgroundJob)
            .where(
                BackgroundJob.job_id == job_id,
                BackgroundJob.status == STATUS_IN_PROGRESS,
                BackgroundJob.attempts == attempts,
                BackgroundJob.deleted.is_(False),
            )
            .values(leased_until=leased_until)
        )
        session.commit()
        return bool(result.rowcount)


def claim_next(
    scope: Scope, lease_seconds: int = LEASE_SECONDS,
) -> dict[str, Any] | None:
    """Lease the oldest due job; return its payload or None."""
    now = now_utc()
    with scope() as session:
        candidates = (
            session.query(BackgroundJob.id)
            .filter(_due_condition(now))
            .order_by(BackgroundJob.id)
            .limit(5)
            .all()
        )
        for (row_id,) in candidates:
            if _claim_one(session, row_id, now, lease_seconds):
                row = session.get(BackgroundJob, row_id)
                return _payload(row) if row is not None else None
    return None

__all__ = ["claim_next", "renew_lease"]
