"""Throwaway-SQLite proof for migration 5534cbdb1c6e.

Runs the real revision's upgrade/downgrade (loaded through
the same core+extensions revision map production builds)
against an in-memory SQLite engine — never the live compose
database. Asserts the created table matches the
``BackgroundJob`` model (columns, uniques, indexes), that
upgrade is idempotent, and that the production queue code
works on the migrated table.
"""

from __future__ import annotations

import functools
from types import ModuleType

import sqlalchemy as sa
from alembic import op
from alembic.runtime.migration import MigrationContext
from sqlite_substrate_helpers import session_scope_on

from airunner_engine.database.db.engine import (
    create_configured_engine,
)
from airunner_engine.database.models.background_job import (
    BackgroundJob,
)
from airunner_engine.tasks import job_progress, job_queue

_REVISION = "5534cbdb1c6e"


def _load_migration() -> ModuleType:
    """Load the background-jobs revision module."""
    from migration_test_helpers import load_migration_module

    return load_migration_module(_REVISION)


def _run(engine: sa.Engine, step: str) -> None:
    """Run one migration step (``upgrade``/``downgrade``)."""
    migration = _load_migration()
    with engine.begin() as conn:
        ctx = MigrationContext.configure(conn)
        with op.Operations.context(ctx):
            getattr(migration, step)()


def _table_names(engine: sa.Engine) -> list[str]:
    """Return the table names on *engine*."""
    return sa.inspect(engine).get_table_names()


def test_revision_chains_after_current_head() -> None:
    """The revision hangs off a98d0d93af47 (checkpoint table)."""
    migration = _load_migration()
    assert migration.revision == _REVISION
    assert migration.down_revision == "a98d0d93af47"


def test_upgrade_creates_model_table_idempotently() -> None:
    """Upgrade twice: table matches the model, queue works."""
    engine = create_configured_engine("sqlite://")
    try:
        _run(engine, "upgrade")
        _run(engine, "upgrade")
        assert "background_jobs" in _table_names(engine)
        _assert_schema_matches_model(engine)
        scope = functools.partial(session_scope_on, engine)
        job_id = job_queue.enqueue(scope, "tests.migrated.ok")
        row = job_progress.read_job(scope, job_id)
        assert row is not None and row["status"] == "pending"
    finally:
        engine.dispose()


def _assert_schema_matches_model(engine: sa.Engine) -> None:
    """Assert columns/uniques/indexes equal the model's."""
    inspector = sa.inspect(engine)
    migrated = {
        c["name"] for c in inspector.get_columns("background_jobs")
    }
    modeled = {c.name for c in BackgroundJob.__table__.columns}
    assert migrated == modeled
    uniques = {
        tuple(u["column_names"])
        for u in inspector.get_unique_constraints("background_jobs")
    }
    assert ("job_id",) in uniques
    assert ("idempotency_key",) in uniques
    indexes = {
        i["name"] for i in inspector.get_indexes("background_jobs")
    }
    for col in ("job_id", "name", "status", "tenant_key"):
        assert f"ix_background_jobs_{col}" in indexes


def test_downgrade_drops_table_idempotently() -> None:
    """Downgrade twice: the table is gone, no error."""
    engine = create_configured_engine("sqlite://")
    try:
        _run(engine, "upgrade")
        _run(engine, "downgrade")
        _run(engine, "downgrade")
        assert "background_jobs" not in _table_names(engine)
    finally:
        engine.dispose()
