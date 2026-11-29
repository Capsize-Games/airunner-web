"""Add explicit Capsize account and companion identity links.

Revision ID: c0f284099bdf
Revises: f83d163b1dcb
Create Date: 2026-10-04 11:38:52.888587
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c0f284099bdf"
down_revision: str | None = "f83d163b1dcb"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None
# NOTE: core must not depend_on extension revision 06897b66af99;
# the cross-tree edge made a bare core-only ScriptDirectory fail with
# KeyError before any test logic. FK to public.accounts is created
# at upgrade time; auth migrations run via extension paths in prod.

IDENTITY_TABLE = "uwuchat_capsize_account_identities"
PERSONA_TABLE = "uwuchat_companion_persona_links"


def _table_exists(table: str) -> bool:
    """Inspect only the shared public schema."""
    return sa.inspect(op.get_bind()).has_table(table, schema="public")


def _create_identity_table() -> None:
    """Create the external-subject mapping with account ownership."""
    op.create_table(
        IDENTITY_TABLE,
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("issuer", sa.String(length=512), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.Column("deleted", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_id"], ["public.accounts.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_id", "issuer", name="uq_uwu_capsize_owner"),
        sa.UniqueConstraint("issuer", "subject", name="uq_uwu_capsize_subject"),
        schema="public",
    )


def _create_persona_table() -> None:
    """Create the owner-approved Discord persona mapping."""
    op.create_table(
        PERSONA_TABLE,
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("account_id", sa.Integer(), nullable=False),
        sa.Column("chatbot_id", sa.Integer(), nullable=False),
        sa.Column("discord_persona_name", sa.String(length=128), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=True),
        sa.Column("deleted", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["account_id"], ["public.accounts.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_id", "chatbot_id", name="uq_uwu_persona_chatbot"),
        sa.UniqueConstraint("discord_persona_name"),
        schema="public",
    )


def _create_index(table: str, index: str) -> None:
    """Add the account lookup index if a prior partial run omitted it."""
    indexes = sa.inspect(op.get_bind()).get_indexes(table, schema="public")
    if not any(item["name"] == index for item in indexes):
        op.create_index(index, table, ["account_id"], schema="public")


def upgrade() -> None:
    """Create public mappings without touching tenant tables or existing rows."""
    if not _table_exists(IDENTITY_TABLE):
        _create_identity_table()
    if not _table_exists(PERSONA_TABLE):
        _create_persona_table()
    _create_index(IDENTITY_TABLE, "ix_public_uwuchat_capsize_account_identities_account_id")
    _create_index(PERSONA_TABLE, "ix_public_uwuchat_companion_persona_links_account_id")


def downgrade() -> None:
    """Retain mappings because they contain owner-approved identity links."""
