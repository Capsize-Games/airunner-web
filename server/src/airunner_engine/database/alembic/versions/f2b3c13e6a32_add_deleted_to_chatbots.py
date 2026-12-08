"""Add deleted to chatbots for soft-delete roster filtering.

Revision ID: f2b3c13e6a32
Revises: f2b3c13e6a31
Create Date: 2026-12-08
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f2b3c13e6a32"
down_revision: str | None = "f2b3c13e6a31"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Soft-delete flag. ``BaseModel`` provides the ORM attribute, but the
# pre-existing tenant schemas built by Alembic never gained the
# column, so roster/exporter/sync queries filtering on
# ``Chatbot.deleted`` raised ``UndefinedColumn`` on Postgres. The
# ``server_default`` backfills existing rows to ``FALSE`` atomically
# and keeps raw-SQL inserts working.


def _table_exists(table: str) -> bool:
    """Return whether *table* exists in the current schema."""
    conn = op.get_bind()
    return sa.inspect(conn).has_table(table)


def _column_exists(table: str, column: str) -> bool:
    """Return whether *column* exists on *table* in this schema."""
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    return column in [c["name"] for c in inspector.get_columns(table)]


def upgrade() -> None:
    """Add ``chatbots.deleted`` idempotently, backfilling rows."""
    if not _table_exists("chatbots"):
        return
    if _column_exists("chatbots", "deleted"):
        return
    op.add_column(
        "chatbots",
        sa.Column(
            "deleted",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    """Drop ``chatbots.deleted`` if present."""
    if not _table_exists("chatbots"):
        return
    if _column_exists("chatbots", "deleted"):
        op.drop_column("chatbots", "deleted")
