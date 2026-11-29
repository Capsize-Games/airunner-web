"""Repair missing account ban columns.

Revision ID: b701f49e58e0
Revises: d9c31c3eda7b
Create Date: 2026-10-04 10:44:04.812261

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from extensions.auth.server.migration_utils import has_column

# revision identifiers, used by Alembic.
revision: str = "b701f49e58e0"
down_revision: str | None = "d9c31c3eda7b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if not has_column("accounts", "is_banned"):
        op.add_column(
            "accounts",
            sa.Column("is_banned", sa.Boolean(), nullable=True),
        )
    if not has_column("accounts", "ban_reason"):
        op.add_column(
            "accounts",
            sa.Column("ban_reason", sa.String(), nullable=True),
        )


def downgrade() -> None:
    if has_column("accounts", "ban_reason"):
        op.drop_column("accounts", "ban_reason")
    if has_column("accounts", "is_banned"):
        op.drop_column("accounts", "is_banned")
