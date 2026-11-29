"""Service-owned engine helpers for migrations and DB setup.

Reads the active database URL from the settings module. PostgreSQL
remains the shipped default; SQLite URLs additionally get the WAL,
busy-timeout and foreign-key pragmas the Local Node needs (copied
from the airunnerdesktop services engine of the same name, plus
``PRAGMA foreign_keys=ON`` so ``ondelete`` cascades fire). SQLite
engines also translate the ``public`` schema qualifier away (see
``create_configured_engine``): the 10 models declaring
``{"schema": "public"}`` keep that qualifier on PostgreSQL, where
it is load-bearing for tenant isolation, but SQLite has no
``public`` database and rejects the qualified name outright.
"""

from __future__ import annotations

from typing import Any

import sqlalchemy as sa
from alembic import op
from sqlalchemy import create_engine, event

SQLITE_BUSY_TIMEOUT_MS = 5000


def _is_sqlite_url(db_url: object) -> bool:
    """Return whether one database URL targets SQLite."""
    return str(db_url).lower().startswith("sqlite")


def _configure_sqlite_connection(
    dbapi_connection: Any,
    _connection_record: Any,
) -> None:
    """Apply SQLite pragmas used for local concurrent access."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute(f"PRAGMA busy_timeout={SQLITE_BUSY_TIMEOUT_MS}")
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


def create_configured_engine(
    db_url: object, **kwargs: object
) -> sa.Engine:
    """Create one SQLAlchemy engine with AIRunner defaults applied.

    Every runtime engine is built here (tenant/public sessions,
    the SQLite baseline, auth storage), so the SQLite-only
    ``public`` schema translation below applies uniformly; no
    model loses its PostgreSQL qualifier.
    """
    if _is_sqlite_url(db_url):
        kwargs.setdefault("connect_args", {"check_same_thread": False})
    engine = create_engine(db_url, **kwargs)
    if _is_sqlite_url(db_url):
        engine = engine.execution_options(
            schema_translate_map={"public": None}
        )
        event.listen(engine, "connect", _configure_sqlite_connection)
    return engine


def get_connection():
    """Return the active Alembic bind connection."""
    return op.get_bind()


def get_inspector():
    """Return one SQLAlchemy inspector for the active Alembic bind."""
    return sa.inspect(get_connection())


__all__ = [
    "SQLITE_BUSY_TIMEOUT_MS",
    "create_configured_engine",
    "get_connection",
    "get_inspector",
]
