"""Durable background-job row for the in-process job runner.

One row per enqueued unit of background work on the single-node
(Local Node) path, where there is no Redis broker and no Celery
worker: the queue, the lease, the retry state and the
client-visible progress all live on this row. The progress fields
(``status``/``current``/``total``/``label``/``error``) mirror the
Redis job-progress hash in ``tasks/redis_client.py`` so the admin
jobs surface can read either store with the same response shape.

``job_id`` is the public handle (the Celery task id's role):
callers enqueue, poll and revoke by it. ``idempotency_key`` is
unique when present, so a duplicate enqueue is unrepresentable
rather than merely unlikely (the mailbox-lock replacement).
"""

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Integer,
    String,
    Text,
)

from airunner_engine.database.base import BaseModel

STATUS_PENDING = "pending"
STATUS_IN_PROGRESS = "in_progress"
STATUS_COMPLETE = "complete"
STATUS_ERROR = "error"
STATUS_REVOKED = "revoked"


class BackgroundJob(BaseModel):
    """One queued/leased/finished unit of background work."""

    __tablename__ = "background_jobs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    job_id = Column(String, nullable=False, unique=True, index=True)
    name = Column(String, nullable=False, index=True)
    args = Column(JSON, nullable=False, default=list)
    kwargs = Column(JSON, nullable=False, default=dict)
    status = Column(
        String, nullable=False, default=STATUS_PENDING, index=True,
    )
    current = Column(Integer, nullable=False, default=0)
    total = Column(Integer, nullable=False, default=0)
    label = Column(String, nullable=False, default="")
    error = Column(Text, nullable=False, default="")
    tenant_key = Column(String, nullable=False, default="", index=True)
    idempotency_key = Column(String, nullable=True, unique=True)
    run_after = Column(DateTime, nullable=True)
    leased_until = Column(DateTime, nullable=True)
    attempts = Column(Integer, nullable=False, default=0)
    max_attempts = Column(Integer, nullable=False, default=3)
    cancel_requested = Column(Boolean, nullable=False, default=False)


__all__ = [
    "STATUS_COMPLETE",
    "STATUS_ERROR",
    "STATUS_IN_PROGRESS",
    "STATUS_PENDING",
    "STATUS_REVOKED",
    "BackgroundJob",
]
