"""Add deleted column to rooms, room_memberships, room_messages.

BaseModel provides a soft-delete 'deleted' column; the original rooms
migration used 'is_active' instead, causing UndefinedColumn errors.

The rooms tables were later extracted from the application, so on a
database built from the current models they do not exist at all.
Probing a missing table raises ``NoSuchTableError``, which aborted the
whole upgrade — a fresh install could not migrate past this revision.
Each table is therefore checked for existence before its column is.

Revision ID: be9c1a2d3e73
Revises: be9c1a2d3e72
Create Date: 2026-06-17
"""

from typing import Union

import sqlalchemy as sa
from alembic import op

revision: str = "be9c1a2d3e73"
down_revision: Union[str, None] = "be9c1a2d3e72"
branch_labels = None
depends_on = None

_TABLES = ("rooms", "room_memberships", "room_messages")


def _table_exists(table: str) -> bool:
    conn = op.get_bind()
    return sa.inspect(conn).has_table(table)


def _column_exists(table: str, column: str) -> bool:
    conn = op.get_bind()
    return column in [
        c["name"] for c in sa.inspect(conn).get_columns(table)
    ]


def upgrade() -> None:
    for table in _TABLES:
        if not _table_exists(table):
            continue
        if not _column_exists(table, "deleted"):
            op.execute(
                f"ALTER TABLE {table} "
                f"ADD COLUMN deleted BOOLEAN NOT NULL DEFAULT FALSE"
            )


def downgrade() -> None:
    for table in _TABLES:
        if not _table_exists(table):
            continue
        if _column_exists(table, "deleted"):
            op.execute(
                f"ALTER TABLE {table} DROP COLUMN deleted"
            )
