"""Add UwUChat portable identity and conversation mapping tables.

Revision ID: f83d163b1dca
Revises: f83d163b1dc9
Create Date: 2026-10-03 00:00:00.000000

The tables live in each authenticated account's tenant schema. The migration
is repeatable because tenant migrations run once per tenant against the same
Alembic history.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f83d163b1dca"
down_revision: str | None = "f83d163b1dc9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _table_exists(table: str) -> bool:
    """Check a table using the current tenant search path."""
    conn = op.get_bind()
    return bool(
        conn.execute(sa.text(f"SELECT to_regclass('{table}')")).scalar()
    )


def upgrade() -> None:
    """Create stable-character and source-conversation mappings."""
    if not _table_exists("uwuchat_portable_identities"):
        op.create_table(
            "uwuchat_portable_identities",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("chatbot_id", sa.Integer(), nullable=False),
            sa.Column("portable_id", sa.String(36), nullable=False),
            sa.Column("identity_revision", sa.String(64), nullable=True),
            sa.Column("memory_revision", sa.String(64), nullable=True),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.Column(
                "deleted", sa.Boolean(), nullable=False,
                server_default=sa.false(),
            ),
            sa.ForeignKeyConstraint(
                ["chatbot_id"], ["chatbots.id"], ondelete="CASCADE"
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("chatbot_id"),
            sa.UniqueConstraint("portable_id"),
        )
        op.create_index(
            "ix_uwuchat_portable_identities_chatbot_id",
            "uwuchat_portable_identities",
            ["chatbot_id"],
        )
        op.create_index(
            "ix_uwuchat_portable_identities_portable_id",
            "uwuchat_portable_identities",
            ["portable_id"],
        )

    if not _table_exists("uwuchat_portable_conversations"):
        op.create_table(
            "uwuchat_portable_conversations",
            sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
            sa.Column("portable_id", sa.String(36), nullable=False),
            sa.Column("source_id", sa.String(36), nullable=False),
            sa.Column("conversation_id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=True),
            sa.Column("updated_at", sa.DateTime(), nullable=True),
            sa.Column(
                "deleted", sa.Boolean(), nullable=False,
                server_default=sa.false(),
            ),
            sa.ForeignKeyConstraint(
                ["conversation_id"], ["conversations.id"],
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("conversation_id"),
            sa.UniqueConstraint(
                "portable_id", "source_id",
                name="uq_uwuchat_portable_conversation_source",
            ),
        )
        op.create_index(
            "ix_uwuchat_portable_conversations_portable_id",
            "uwuchat_portable_conversations",
            ["portable_id"],
        )
        op.create_index(
            "ix_uwuchat_portable_conversations_conversation_id",
            "uwuchat_portable_conversations",
            ["conversation_id"],
        )


def downgrade() -> None:
    """Remove only portable mapping tables."""
    if _table_exists("uwuchat_portable_conversations"):
        op.drop_table("uwuchat_portable_conversations")
    if _table_exists("uwuchat_portable_identities"):
        op.drop_table("uwuchat_portable_identities")
