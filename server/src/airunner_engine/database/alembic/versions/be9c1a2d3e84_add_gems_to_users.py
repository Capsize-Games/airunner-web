"""No-op: the gems column this once added is gone with the economy.

Originally added ``users.gems`` for the gem economy. That system was
extracted to ``uwuchat-worldsystems`` (issue #207) and the column is no
longer on the model, so creating it on a fresh database would only
produce dead schema.

The revision is kept and stubbed rather than deleted, deliberately: it
has already run against existing tenant schemas, and
``be9c1a2d3e85_add_user_profile_fields`` names it as ``down_revision``.
Deleting the file would break the chain in both directions — alembic
would fail to locate the revision recorded in every existing database,
and to resolve the one that follows it.

Existing databases keep their ``users.gems`` column. It is unused and
harmless; dropping it would need its own forward migration, run against
every tenant schema, which is not worth doing for a column nothing
reads.

Revision ID: be9c1a2d3e84
Revises: be9c1a2d3e83
Create Date: 2026-06-20
"""

revision = "be9c1a2d3e84"
down_revision = "be9c1a2d3e83"
branch_labels = None
depends_on = None


def upgrade():
    """No-op — see the module docstring."""


def downgrade():
    """No-op — the column is never created by this revision now."""
