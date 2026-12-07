"""Widen newly encrypted text/JSON columns to TEXT.

Revision ID: f2b3c13e6a31
Revises: f2b3c13e6a30
Create Date: 2026-12-07

Idempotent: probes table and column existence and current column type
before issuing ALTER COLUMN, so it runs safely across every tenant
schema and on fresh/SQLite schemas.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f2b3c13e6a31"
down_revision: str | None = "f2b3c13e6a30"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TENANT_TEXT_COLUMNS: tuple[tuple[str, str], ...] = (
    ("chat_sessions", "key_topics"),
    ("posts", "context_snapshot"),
    ("email_contacts", "display_name"),
)

_PUBLIC_TEXT_COLUMNS: tuple[tuple[str, str], ...] = (
    ("discord_gateway_message_logs", "incoming_text"),
    ("discord_gateway_message_logs", "reply_text"),
)


def _column_info(
    table: str, column: str, schema: str | None = None
) -> dict | None:
    """Return SQLAlchemy column metadata when table and column exist."""
    inspector = sa.inspect(op.get_bind())
    if not inspector.has_table(table, schema=schema):
        return None
    for col in inspector.get_columns(table, schema=schema):
        if col["name"] == column:
            return col
    return None


def _widen_to_text(
    table: str, column: str, schema: str | None = None
) -> None:
    """Alter *table.column* to ``TEXT`` on PostgreSQL when not already TEXT."""
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    info = _column_info(table, column, schema=schema)
    if info is None:
        return
    if isinstance(info["type"], sa.Text):
        return
    op.alter_column(
        table,
        column,
        type_=sa.Text(),
        postgresql_using=f"{column}::text",
        schema=schema,
    )


def upgrade() -> None:
    """Widen JSON/VARCHAR columns that now store AEAD ciphertext to TEXT."""
    for table, column in _TENANT_TEXT_COLUMNS:
        _widen_to_text(table, column)
    for table, column in _PUBLIC_TEXT_COLUMNS:
        _widen_to_text(table, column, schema="public")


def downgrade() -> None:
    """Encrypted TEXT columns cannot safely narrow back to VARCHAR/JSON."""
    return
