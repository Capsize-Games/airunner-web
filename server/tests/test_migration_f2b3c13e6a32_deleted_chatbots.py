"""Tests for migration f2b3c13e6a32 (``chatbots.deleted``).

Reproduces the deleted-bot roster leak: ``Chatbot.deleted`` queries
in the roster bootstrap, the portable exporter, and the background
tasks fail against tenant schemas that predate the column. The
migration must add it idempotently and backfill existing rows.
"""
from __future__ import annotations

import importlib

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, text


def _load() -> object:
    """Import the migration module under test."""
    name = (
        "airunner_engine.database.alembic.versions."
        "f2b3c13e6a32_add_deleted_to_chatbots"
    )
    return importlib.import_module(name)


def test_revision_chains_off_chatbot_tip() -> None:
    """The migration exists and chains off f2b3c13e6a31."""
    mod = _load()
    assert mod.revision == "f2b3c13e6a32"
    assert mod.down_revision == "f2b3c13e6a31"


def _old_schema_conn():
    """Return a sqlite connection with a pre-column chatbots table."""
    engine = create_engine("sqlite://")
    conn = engine.connect()
    conn.execute(
        text(
            "CREATE TABLE chatbots ("
            "id INTEGER PRIMARY KEY, "
            "name VARCHAR(255))"
        )
    )
    conn.execute(text("INSERT INTO chatbots (name) VALUES ('UwU')"))
    conn.commit()
    return conn


def _run_upgrade(conn) -> None:
    mod = _load()
    ctx = MigrationContext.configure(conn)
    with Operations.context(ctx):
        mod.upgrade()


def _columns(conn) -> list[str]:
    import sqlalchemy as sa

    insp = sa.inspect(conn)
    return [c["name"] for c in insp.get_columns("chatbots")]


def test_upgrade_adds_deleted_backfilled_false() -> None:
    """Upgrade adds the column and backfills existing rows."""
    conn = _old_schema_conn()
    try:
        _run_upgrade(conn)
        assert "deleted" in _columns(conn)
        rows = conn.execute(
            text("SELECT deleted FROM chatbots")
        ).fetchall()
        assert rows and all(r[0] in (0, False) for r in rows)
    finally:
        conn.close()


def test_upgrade_is_idempotent() -> None:
    """Re-running upgrade against a migrated schema is a no-op."""
    conn = _old_schema_conn()
    try:
        _run_upgrade(conn)
        _run_upgrade(conn)
        assert "deleted" in _columns(conn)
        count = conn.execute(
            text("SELECT COUNT(*) FROM chatbots")
        ).scalar()
        assert count == 1
    finally:
        conn.close()


def test_upgrade_skips_missing_table() -> None:
    """Upgrade on a schema without chatbots does not raise."""
    engine = create_engine("sqlite://")
    conn = engine.connect()
    try:
        _run_upgrade(conn)
    finally:
        conn.close()


def test_downgrade_drops_deleted() -> None:
    """Downgrade removes the column when present."""
    mod = _load()
    conn = _old_schema_conn()
    try:
        _run_upgrade(conn)
        ctx = MigrationContext.configure(conn)
        with Operations.context(ctx):
            mod.downgrade()
        assert "deleted" not in _columns(conn)
    finally:
        conn.close()


def test_orm_deleted_matches_migrated_schema() -> None:
    """The ORM column carries the same NOT NULL + default contract."""
    from airunner_engine.database.models.chatbot import Chatbot

    col = Chatbot.__table__.columns["deleted"]
    assert col.nullable is False
    assert col.server_default is not None
    assert col.default is not None
