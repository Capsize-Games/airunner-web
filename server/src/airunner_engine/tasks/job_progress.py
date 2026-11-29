"""Client-visible job progress on the ``background_jobs`` table.

The read/write surface the admin jobs routes consume, in the
exact dict shape the Redis job-progress hashes produced
(``tasks/redis_client.job_progress_read`` plus ``tenant_key``,
which the admin list already emitted from the hash). Workers
update ``current``/``total``/``label`` as they go; terminal
status and error text are written by ``job_queue.finish``.
"""

from __future__ import annotations

from typing import Any

from airunner_engine.database.models.background_job import (
    BackgroundJob,
)
from airunner_engine.tasks.job_queue import Scope, row_for


def write_progress(
    scope: Scope, job_id: str, current: int, total: int,
    label: str = "",
) -> None:
    """Update one job's client-visible progress columns."""
    with scope() as session:
        row = row_for(session, job_id)
        if row is not None:
            row.current, row.total, row.label = current, total, label


def progress_dict(row: BackgroundJob) -> dict[str, Any]:
    """Return one row in the Redis job-progress response shape."""
    return {
        "job_id": row.job_id,
        "status": row.status,
        "current": int(row.current or 0),
        "total": int(row.total or 0),
        "label": row.label or "",
        "error": row.error or "",
        "tenant_key": row.tenant_key or "",
    }


def read_job(scope: Scope, job_id: str) -> dict[str, Any] | None:
    """Return one job's progress dict, or None when unknown."""
    with scope() as session:
        row = row_for(session, job_id)
        return progress_dict(row) if row is not None else None


def list_jobs(
    scope: Scope, status: str = "", tenant_key: str = "",
) -> list[dict[str, Any]]:
    """Return progress dicts, optionally filtered like admin's."""
    with scope() as session:
        query = session.query(BackgroundJob).filter(
            BackgroundJob.deleted.is_(False),
        )
        if status:
            query = query.filter(BackgroundJob.status == status)
        if tenant_key:
            query = query.filter(
                BackgroundJob.tenant_key == tenant_key,
            )
        rows = query.order_by(BackgroundJob.id).all()
        return [progress_dict(row) for row in rows]


__all__ = [
    "list_jobs",
    "progress_dict",
    "read_job",
    "write_progress",
]
