"""Add dev-mode fields to headlesscode_sessions.

Revision ID: f2b3c13e6a30
Revises: f2b3c13e6a29
Create Date: 2026-11-01

Dev mode (P4a/P4b) records which harness owns a session and,
once the worktree is sent to the Conductor pipeline, the
changeset it became and the board card it is linked to.
Idempotent: probes column existence before DDL, per-tenant.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f2b3c13e6a30"
down_revision: str | None = "f2b3c13e6a29"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "headlesscode_sessions"
_COLUMNS = (
    ("harness", sa.String(32), "headlesscode"),
    ("conductor_change_id", sa.String(64), None),
    ("board_card_id", sa.String(64), None),
)


def _column_exists(column: str) -> bool:
    """Return whether *column* exists on the sessions table."""
    conn = op.get_bind()
    names = [c["name"] for c in sa.inspect(conn).get_columns(_TABLE)]
    return column in names


def _table_exists() -> bool:
    """Return whether the sessions table exists in this schema."""
    inspector = sa.inspect(op.get_bind())
    return _TABLE in inspector.get_table_names()


def upgrade() -> None:
    """Add harness/conductor_change_id/board_card_id when missing."""
    if not _table_exists():
        return
    for name, col_type, default in _COLUMNS:
        if _column_exists(name):
            continue
        op.add_column(
            _TABLE,
            sa.Column(
                name, col_type, nullable=default is None,
                server_default=default,
            ),
        )


def downgrade() -> None:
    """Drop the dev-mode columns when present."""
    if not _table_exists():
        return
    for name, _col_type, _default in reversed(_COLUMNS):
        if _column_exists(name):
            op.drop_column(_TABLE, name)
