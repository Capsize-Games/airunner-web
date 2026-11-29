"""Repair auth token and waitlist BaseModel columns.

Revision ID: 06897b66af99
Revises: b701f49e58e0
Create Date: 2026-10-04 10:51:48.042145

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from extensions.auth.server.migration_utils import has_column

# revision identifiers, used by Alembic.
revision: str = "06897b66af99"
down_revision: str | None = "b701f49e58e0"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table in ("password_reset_tokens", "waitlist_entries"):
        _add_base_columns(table)


def _add_base_columns(table: str) -> None:
    """Add the two inherited BaseModel columns if they are missing."""
    if not has_column(table, "updated_at"):
        op.add_column(table, sa.Column("updated_at", sa.DateTime()))
    if not has_column(table, "deleted"):
        op.add_column(
            table,
            sa.Column(
                "deleted", sa.Boolean(), nullable=False,
                server_default=sa.false(),
            ),
        )


def downgrade() -> None:
    """Keep compatibility columns because they may predate this revision."""
