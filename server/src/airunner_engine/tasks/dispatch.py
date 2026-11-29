"""Task-backend selector: Celery (hosted) or in-DB (Local Node).

``AIRUNNER_TASK_RUNNER`` picks the backend. Unset or ``celery``
keeps the hosted path exactly as before — every function here
delegates to the same Celery/Redis calls the call sites made
inline. ``inprocess`` routes enqueue/revoke/status to the
``background_jobs`` table (``job_queue``) drained by
``job_runner.JobRunner``, so a node with no Redis and no
Celery worker still runs background work durably.

Only the client-visible surfaces are abstracted here:
``send_task`` (enqueue by name), ``revoke_task``, and the
admin jobs reads (``read_job``/``list_jobs``), whose response
shapes are identical on both backends.
"""

from __future__ import annotations

import datetime
import os
from typing import Any

from airunner_engine.tasks import job_progress, job_queue

_ENV_VAR = "AIRUNNER_TASK_RUNNER"
INPROCESS = "inprocess"


def inprocess_enabled() -> bool:
    """Return whether the in-DB backend is selected by env."""
    return os.environ.get(_ENV_VAR, "").strip().lower() == INPROCESS


def _celery_options(
    queue: str | None,
    countdown: float | None,
    task_id: str | None,
) -> dict[str, Any]:
    """Return only the Celery options the caller actually set."""
    options: dict[str, Any] = {}
    if queue is not None:
        options["queue"] = queue
    if countdown is not None:
        options["countdown"] = countdown
    if task_id is not None:
        options["task_id"] = task_id
    return options


def _run_after(
    countdown: float | None,
) -> datetime.datetime | None:
    """Return the in-DB due time for a Celery-style *countdown*."""
    if countdown is None:
        return None
    delay = datetime.timedelta(seconds=countdown)
    return job_queue.now_utc() + delay


def send_task(
    name: str,
    args: list | None = None,
    kwargs: dict | None = None,
    tenant_key: str = "",
    idempotency_key: str | None = None,
    scope: job_queue.Scope = job_queue.default_scope,
    queue: str | None = None,
    countdown: float | None = None,
    task_id: str | None = None,
) -> str:
    """Enqueue *name* on the selected backend; return the job id.

    ``queue``/``countdown``/``task_id`` mirror the Celery
    ``apply_async`` options the ported producers used. On the
    Celery branch they are passed through literally (and only
    when set, so existing callers keep the exact prior call).
    In-process there is a single queue, so ``queue`` is
    accepted and ignored; ``countdown`` becomes the job's
    ``run_after``, and ``task_id`` becomes its
    ``idempotency_key`` (an explicit *idempotency_key* wins).
    """
    if inprocess_enabled():
        key = idempotency_key
        if key is None:
            key = task_id
        return job_queue.enqueue(
            scope, name, args=args, kwargs=kwargs,
            tenant_key=tenant_key, idempotency_key=key,
            run_after=_run_after(countdown),
        )
    from airunner_engine.tasks.celery_app import app

    options = _celery_options(queue, countdown, task_id)
    result = app.send_task(name, args=args, kwargs=kwargs, **options)
    return str(result.id)


def revoke_task(
    job_id: str,
    scope: job_queue.Scope = job_queue.default_scope,
) -> bool:
    """Revoke *job_id* on the selected backend.

    Celery path: ``control.revoke(terminate=True)`` and
    nothing else — progress cleanup is the caller's separate
    step (:func:`delete_job_progress`), exactly as the inline
    calls ordered it. Raises on broker failure, as they did.
    """
    if inprocess_enabled():
        return job_queue.revoke(scope, job_id)
    from airunner_engine.tasks.celery_app import app as celery_app

    celery_app.control.revoke(job_id, terminate=True)
    return True


def delete_job_progress(job_id: str) -> None:
    """Drop *job_id*'s standalone progress record, if any.

    Celery path: delete the Redis progress hash (raising on
    Redis failure, as the inline call did). In-process jobs
    keep progress on the job row itself, so there is no
    separate record to drop.
    """
    if inprocess_enabled():
        return
    from airunner_engine.tasks.redis_client import (
        job_progress_delete,
    )

    job_progress_delete(job_id)


def read_job(
    job_id: str,
    scope: job_queue.Scope = job_queue.default_scope,
) -> dict[str, Any] | None:
    """Return one job's progress dict from the selected backend."""
    if inprocess_enabled():
        return job_progress.read_job(scope, job_id)
    from airunner_engine.tasks.redis_client import job_progress_read

    return job_progress_read(job_id)


def list_jobs(
    status: str = "",
    tenant_key: str = "",
    scope: job_queue.Scope = job_queue.default_scope,
) -> list[dict[str, Any]]:
    """Return job progress dicts from the selected backend."""
    if inprocess_enabled():
        return job_progress.list_jobs(scope, status, tenant_key)
    return _list_jobs_redis(status, tenant_key)


def _list_jobs_redis(
    status: str, tenant_key: str,
) -> list[dict[str, Any]]:
    """Scan the Redis job-progress hashes (hosted behavior)."""
    from airunner_engine.tasks.redis_client import cache_redis

    jobs: list[dict[str, Any]] = []
    redis = cache_redis()
    for key in redis.scan_iter(match="job:*", count=100):
        data = redis.hgetall(key)
        if not data:
            continue
        if status and data.get("status", "") != status:
            continue
        if tenant_key and data.get("tenant_key", "") != tenant_key:
            continue
        jobs.append(_redis_progress_dict(key, data))
    return jobs


def _redis_progress_dict(
    key: str, data: dict,
) -> dict[str, Any]:
    """Return one Redis hash in the admin response shape."""
    return {
        "job_id": key[len("job:"):],
        "status": data.get("status", ""),
        "current": int(data.get("current", 0)),
        "total": int(data.get("total", 0)),
        "label": data.get("label", ""),
        "error": data.get("error", ""),
        "tenant_key": data.get("tenant_key", ""),
    }


__all__ = [
    "delete_job_progress",
    "inprocess_enabled",
    "list_jobs",
    "read_job",
    "revoke_task",
    "send_task",
]
