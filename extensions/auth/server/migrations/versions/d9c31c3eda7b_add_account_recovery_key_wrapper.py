"""Add account recovery-key wrapper columns.

Revision ID: d9c31c3eda7b
Revises: auth_014
Create Date: 2026-10-04 10:42:11.025827

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from extensions.auth.server.migration_utils import has_column

# revision identifiers, used by Alembic.
revision: str = "d9c31c3eda7b"
down_revision: str | None = "auth_014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if not has_column("accounts", "recovery_wrapped_dek"):
        op.add_column(
            "accounts",
            sa.Column("recovery_wrapped_dek", sa.Text(), nullable=True),
        )
    if not has_column("accounts", "recovery_key_created_at"):
        op.add_column(
            "accounts",
            sa.Column("recovery_key_created_at", sa.DateTime(), nullable=True),
        )


def downgrade() -> None:
    if has_column("accounts", "recovery_key_created_at"):
        op.drop_column("accounts", "recovery_key_created_at")
    if has_column("accounts", "recovery_wrapped_dek"):
        op.drop_column("accounts", "recovery_wrapped_dek")
