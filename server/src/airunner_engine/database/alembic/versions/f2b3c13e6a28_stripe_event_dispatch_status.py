"""Track dispatch outcome on stripe_events, not just delivery.

Adds ``status`` and ``claimed_at`` so a webhook whose dispatch failed
can be re-dispatched by Stripe's retry instead of being answered
``already_processed``.  Existing rows predate the claim protocol and
were only written after a delivery was accepted, so they backfill to
``processed`` — re-dispatching historic events would double-apply them.

Revision ID: f2b3c13e6a28
Revises: f2b3c13e6a27
Create Date: 2026-09-16
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f2b3c13e6a28"
down_revision: str | None = "f2b3c13e6a27"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "stripe_events"
_PROCESSED = "processed"
_PENDING = "pending"


def _columns(table: str) -> list[str]:
    """Return the column names of *table*, or [] if it does not exist."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if not inspector.has_table(table):
        return []
    return [c["name"] for c in inspector.get_columns(table)]


def upgrade() -> None:
    """Add the dispatch-status columns idempotently."""
    existing = _columns(_TABLE)
    if not existing:
        return
    if "status" not in existing:
        op.add_column(
            _TABLE,
            sa.Column(
                "status",
                sa.String(length=16),
                nullable=False,
                server_default=_PROCESSED,
            ),
        )
        # New rows are claims, not receipts — they start pending.
        op.alter_column(_TABLE, "status", server_default=_PENDING)
    if "claimed_at" not in existing:
        op.add_column(
            _TABLE,
            sa.Column("claimed_at", sa.DateTime(), nullable=True),
        )


def downgrade() -> None:
    """Drop the dispatch-status columns if present."""
    existing = _columns(_TABLE)
    if "claimed_at" in existing:
        op.drop_column(_TABLE, "claimed_at")
    if "status" in existing:
        op.drop_column(_TABLE, "status")
