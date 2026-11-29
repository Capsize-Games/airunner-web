"""add first_user_message and updated_at index to conversations

Adds a stored ``first_user_message`` column so the conversation list
(sidebar) can render its row label without decrypting the full message
history blob (``Conversation.value``), and an index on ``updated_at``
to drive the list query's ``ORDER BY updated_at DESC LIMIT n``.

``conversations`` is a per-tenant table, so the public-schema run of
this migration (where the table does not exist) is a no-op guarded by
``_table_exists``.  Tenant schemas that pre-date this migration get the
column via ``_materialize_missing_columns`` (ORM-driven) at boot; the
index is created for fresh tables via ``create_all``.

Revision ID: f2b3c13e6a29
Revises: f2b3c13e6a27
Create Date: 2026-08-08
"""
import sqlalchemy as sa
from alembic import op

revision: str = "f2b3c13e6a29"
down_revision = "f2b3c13e6a27"
branch_labels = None
depends_on = None


def _table_exists(table: str) -> bool:
    """Return True if *table* exists in the current (search_path) schema."""
    conn = op.get_bind()
    return table in sa.inspect(conn).get_table_names()


def _column_exists(table: str, column: str) -> bool:
    """Return True if *column* exists on *table*."""
    conn = op.get_bind()
    return column in [
        c["name"] for c in sa.inspect(conn).get_columns(table)
    ]


def _index_exists(table: str, index_name: str) -> bool:
    """Return True if *index_name* exists on *table*."""
    conn = op.get_bind()
    return index_name in [
        i["name"] for i in sa.inspect(conn).get_indexes(table)
    ]


def upgrade() -> None:
    if not _table_exists("conversations"):
        return
    if not _column_exists("conversations", "first_user_message"):
        op.add_column(
            "conversations",
            sa.Column("first_user_message", sa.Text, nullable=True),
        )
    if not _index_exists("conversations", "ix_conversations_updated_at"):
        op.create_index(
            "ix_conversations_updated_at",
            "conversations",
            ["updated_at"],
        )


def downgrade() -> None:
    if not _table_exists("conversations"):
        return
    if _index_exists("conversations", "ix_conversations_updated_at"):
        op.drop_index(
            "ix_conversations_updated_at",
            table_name="conversations",
        )
    if _column_exists("conversations", "first_user_message"):
        op.drop_column("conversations", "first_user_message")
