"""Bind portable mapping foreign keys to the active tenant schema.

Revision ID: f83d163b1dcb
Revises: f83d163b1dca
Create Date: 2026-10-03 00:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f83d163b1dcb"
down_revision: str | None = "f83d163b1dca"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _repair_foreign_key(table: str, column: str, target: str) -> None:
    """Retarget one relation explicitly inside the active tenant schema."""
    connection = op.get_bind()
    schema = connection.exec_driver_sql("SELECT current_schema()").scalar()
    inspector = sa.inspect(connection)
    if not inspector.has_table(table, schema=schema):
        return
    if not inspector.has_table(target, schema=schema):
        raise RuntimeError(
            f"Expected tenant-local target {schema}.{target} is missing"
        )
    constraints = inspector.get_foreign_keys(table, schema=schema)
    if _has_local_target(constraints, column, target, schema):
        return
    _drop_local_constraints(table, constraints, column, schema)
    op.create_foreign_key(
        f"fk_{table}_{column}_{target}", table, target, [column], ["id"],
        source_schema=schema, referent_schema=schema, ondelete="CASCADE",
    )


def _has_local_target(constraints, column: str, target: str, schema: str) -> bool:
    """Check whether the desired same-schema FK is already present."""
    return any(
        item.get("constrained_columns") == [column]
        and item.get("referred_table") == target
        and item.get("referred_schema") == schema
        for item in constraints
    )


def _drop_local_constraints(
    table: str, constraints, column: str, schema: str
) -> None:
    """Remove a stale FK only when it protects the mapping column."""
    for item in constraints:
        if item.get("constrained_columns") == [column] and item.get("name"):
            op.drop_constraint(
                item["name"], table, type_="foreignkey", schema=schema
            )


def upgrade() -> None:
    """Retarget portable mapping foreign keys within each tenant schema."""
    _repair_foreign_key(
        "uwuchat_portable_identities", "chatbot_id", "chatbots"
    )
    _repair_foreign_key(
        "uwuchat_portable_conversations", "conversation_id", "conversations"
    )


def downgrade() -> None:
    """Keep explicit same-schema foreign keys when rolling back."""
