"""Create the durable background-jobs table.

One row per enqueued unit of background work on the
single-node (Local Node) path, where there is no Redis
broker and no Celery worker: the queue, the lease, the
retry state and the client-visible progress all live on
this row (model: ``database/models/background_job.py``,
queue: ``tasks/job_queue.py``). Hand-written for the model
as defined; idempotent like its neighbours because
migrations run against every tenant schema (and the ORM
``create_all`` boot path may already have made the table).

Revision ID: 5534cbdb1c6e
Revises: a98d0d93af47
Create Date: 2026-10-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "5534cbdb1c6e"
down_revision: str | None = "a98d0d93af47"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _table_exists(table: str) -> bool:
    """Return whether *table* exists in the current schema."""
    return table in sa.inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    """Create ``background_jobs`` when missing."""
    if _table_exists("background_jobs"):
        return
    op.create_table(
        "background_jobs",
        sa.Column("id", sa.Integer, primary_key=True,
                  autoincrement=True),
        sa.Column("job_id", sa.String, nullable=False),
        sa.Column("name", sa.String, nullable=False),
        sa.Column("args", sa.JSON, nullable=False),
        sa.Column("kwargs", sa.JSON, nullable=False),
        sa.Column("status", sa.String, nullable=False,
                  server_default="pending"),
        sa.Column("current", sa.Integer, nullable=False,
                  server_default="0"),
        sa.Column("total", sa.Integer, nullable=False,
                  server_default="0"),
        sa.Column("label", sa.String, nullable=False,
                  server_default=""),
        sa.Column("error", sa.Text, nullable=False,
                  server_default=""),
        sa.Column("tenant_key", sa.String, nullable=False,
                  server_default=""),
        sa.Column("idempotency_key", sa.String, nullable=True),
        sa.Column("run_after", sa.DateTime, nullable=True),
        sa.Column("leased_until", sa.DateTime, nullable=True),
        sa.Column("attempts", sa.Integer, nullable=False,
                  server_default="0"),
        sa.Column("max_attempts", sa.Integer, nullable=False,
                  server_default="3"),
        sa.Column("cancel_requested", sa.Boolean, nullable=False,
                  server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime, nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, nullable=False,
                  server_default=sa.func.now()),
        sa.Column("deleted", sa.Boolean, nullable=False,
                  server_default=sa.text("false")),
        sa.UniqueConstraint("job_id", name="uq_background_jobs_job_id"),
        sa.UniqueConstraint(
            "idempotency_key",
            name="uq_background_jobs_idempotency_key",
        ),
        sa.Index("ix_background_jobs_job_id", "job_id"),
        sa.Index("ix_background_jobs_name", "name"),
        sa.Index("ix_background_jobs_status", "status"),
        sa.Index("ix_background_jobs_tenant_key", "tenant_key"),
    )


def downgrade() -> None:
    """Drop ``background_jobs`` if it exists."""
    if _table_exists("background_jobs"):
        op.drop_table("background_jobs")
