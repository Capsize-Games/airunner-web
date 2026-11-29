"""Add Stripe billing linkage columns to accounts.

Revision ID: 1f5af7935b79
Revises: 06897b66af99
Create Date: 2026-10-11

The Stripe webhook and tier lookups have referenced these attributes
for a while, but no migration ever created them, so any subscription
event crashed with AttributeError (#370).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from extensions.auth.server.migration_utils import has_column

# revision identifiers, used by Alembic.
revision: str = "1f5af7935b79"
down_revision: str | None = "06897b66af99"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if not has_column("accounts", "stripe_customer_id"):
        op.add_column(
            "accounts",
            sa.Column("stripe_customer_id", sa.String(64), nullable=True),
        )
    if not has_column("accounts", "stripe_subscription_id"):
        op.add_column(
            "accounts",
            sa.Column("stripe_subscription_id", sa.String(64), nullable=True),
        )
    if not has_column("accounts", "stripe_subscription_tier"):
        op.add_column(
            "accounts",
            sa.Column(
                "stripe_subscription_tier", sa.String(32), nullable=True
            ),
        )
    if not has_column("accounts", "stripe_subscription_status"):
        op.add_column(
            "accounts",
            sa.Column(
                "stripe_subscription_status", sa.String(32), nullable=True
            ),
        )
    if not has_column("accounts", "stripe_current_period_end"):
        op.add_column(
            "accounts",
            sa.Column(
                "stripe_current_period_end", sa.DateTime(), nullable=True
            ),
        )
    if not has_column("accounts", "trial_used"):
        op.add_column(
            "accounts",
            sa.Column("trial_used", sa.Boolean(), nullable=True),
        )


def downgrade() -> None:
    for column in (
        "trial_used",
        "stripe_current_period_end",
        "stripe_subscription_status",
        "stripe_subscription_tier",
        "stripe_subscription_id",
        "stripe_customer_id",
    ):
        if has_column("accounts", column):
            op.drop_column("accounts", column)
