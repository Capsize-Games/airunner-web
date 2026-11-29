"""Shared helpers for the SQLite substrate tests (S1c-1/S1c-2).

DDL side: each variant table is rebuilt from the plain
pre-variant Postgres types so full ``CreateTable`` string
equality can be asserted without a pasted golden blob that
could rot silently. Engine side: in-memory SQLite engines from
``create_configured_engine`` (the factory every runtime session
uses) plus a session scope with the same commit contract as
``session_scope``/``public_session_scope``.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateTable

from airunner_engine.database.base import Base
from airunner_engine.database.db.engine import (
    create_configured_engine,
)


def pg_ddl(table: sa.Table) -> str:
    """Return whitespace-normalized PostgreSQL DDL for one table."""
    ddl = CreateTable(table).compile(dialect=postgresql.dialect())
    return " ".join(str(ddl).split())


def plain_pg_type(
    col_type: sa.types.TypeEngine,
) -> sa.types.TypeEngine:
    """Return the plain pre-variant Postgres type for one column.

    Variant types are rebuilt from scratch (never echoed back);
    an unmapped variant fails loudly instead of self-comparing.
    """
    mapping = getattr(col_type, "_variant_mapping", {}) or {}
    if isinstance(col_type, Vector):
        return Vector(col_type.dim)
    pg_impl = mapping.get("postgresql")
    if isinstance(pg_impl, JSONB):
        return JSONB()
    if isinstance(pg_impl, PgUUID):
        return PgUUID(as_uuid=True)
    if isinstance(col_type, sa.BigInteger) and "sqlite" in mapping:
        return sa.BigInteger()
    if mapping:
        raise AssertionError(f"Unmapped variant type: {col_type!r}")
    return col_type


def _pinned_pg_type(col: sa.Column) -> sa.types.TypeEngine:
    """Return the pinned or plain expected type for one column."""
    table_name = col.table.name if col.table is not None else ""
    if table_name == "document_chunks" and col.name == "embedding":
        return Vector(1024)
    return plain_pg_type(col.type)


def plain_pg_column(col: sa.Column) -> sa.Column:
    """Rebuild one column with its plain Postgres type and FKs.

    The ``document_chunks.embedding`` expectation is pinned to
    ``Vector(1024)`` per-column instead of echoing the live
    column's dimension, so a production dimension change fails
    the DDL equality test instead of moving the goalpost.
    """
    fks = [
        sa.ForeignKey(
            fk.target_fullname,
            ondelete=fk.ondelete,
            onupdate=fk.onupdate,
            name=fk.name,
        )
        for fk in col.foreign_keys
    ]
    return sa.Column(
        col.name,
        _pinned_pg_type(col),
        *fks,
        primary_key=col.primary_key,
        nullable=col.nullable,
        unique=col.unique,
        autoincrement=col.autoincrement,
        default=col.default,
        server_default=col.server_default,
    )


def stub_fk_targets(table: sa.Table, metadata: sa.MetaData) -> None:
    """Create stub tables so rebuilt foreign keys resolve."""
    targets: dict[str, set[str]] = {}
    for col in table.columns:
        for fk in col.foreign_keys:
            targets.setdefault(fk.column.table.name, set()).add(
                fk.column.name
            )
    for name, col_names in targets.items():
        if name != table.name:
            cols = (
                sa.Column(n, sa.Integer, primary_key=True)
                for n in col_names
            )
            sa.Table(name, metadata, *cols)


def plain_pg_table(model: type) -> sa.Table:
    """Rebuild one model's table from plain Postgres types only."""
    table = model.__table__
    metadata = sa.MetaData()
    stub_fk_targets(table, metadata)
    return sa.Table(
        table.name,
        metadata,
        *(plain_pg_column(c) for c in table.columns),
        schema=table.schema,
    )


@contextmanager
def engine_with(*models: type) -> Iterator[sa.Engine]:
    """Yield a configured in-memory SQLite engine with tables."""
    engine = create_configured_engine("sqlite://")
    Base.metadata.create_all(
        engine, tables=[m.__table__ for m in models]
    )
    try:
        yield engine
    finally:
        engine.dispose()


@contextmanager
def session_scope_on(
    engine: sa.Engine,
) -> Iterator[sa.orm.Session]:
    """Yield one session; commit on success, roll back on error."""
    session = sessionmaker(bind=engine)()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def make_account(session: sa.orm.Session) -> int:
    """Insert one minimal auth account row; return its id."""
    from extensions.auth.server.models import Account

    account = Account(
        email="alice@example.io",
        username="alice",
        tenant_schema="tenant_alice",
    )
    session.add(account)
    session.flush()
    return account.id
