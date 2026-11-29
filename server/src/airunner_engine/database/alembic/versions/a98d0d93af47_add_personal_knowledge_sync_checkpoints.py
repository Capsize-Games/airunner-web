"""Add resumable personal-knowledge synchronization cursors.

Revision ID: a98d0d93af47
Revises: c0f284099bdf
Create Date: 2026-09-20
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Re-issued: this revision first landed as f83d163b1dca, colliding with
# the already-applied portable-identity revision of the same id (two
# files, one id — Alembic resolves neither). The duplicate could never
# have applied anywhere, so it is safe to re-issue under a fresh id
# chained after the then-head c0f284099bdf. The DDL is unchanged.
revision: str = "a98d0d93af47"
down_revision: str | None = "c0f284099bdf"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _table_exists(table: str) -> bool:
    """Return whether *table* exists in the current schema."""
    return table in sa.inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    """Create the idempotent synchronization checkpoint table."""
    if _table_exists("personal_knowledge_sync_checkpoints"):
        return
    op.create_table(
        "personal_knowledge_sync_checkpoints",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("chatbot_id", sa.Integer, nullable=False),
        sa.Column("source_subject", sa.String(128), nullable=False),
        sa.Column("last_change_id", sa.BigInteger, nullable=False,
                  server_default="0"),
        sa.Column("records_applied", sa.Integer, nullable=False,
                  server_default="0"),
        sa.Column("status", sa.String(16), nullable=False,
                  server_default="pending"),
        sa.Column("last_error", sa.String(512), nullable=True),
        sa.Column("last_synced_at", sa.DateTime, nullable=True),
        sa.Column("created_at", sa.DateTime, nullable=False,
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, nullable=False,
                  server_default=sa.func.now()),
        sa.Column("deleted", sa.Boolean, nullable=False,
                  server_default=sa.text("false")),
        sa.UniqueConstraint(
            "chatbot_id",
            "source_subject",
            name="uq_personal_knowledge_sync_chatbot_subject",
        ),
    )
def downgrade() -> None:
    """Drop the checkpoint table if it exists."""
    if _table_exists("personal_knowledge_sync_checkpoints"):
        op.drop_table("personal_knowledge_sync_checkpoints")
