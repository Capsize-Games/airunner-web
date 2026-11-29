"""Shared pytest fixtures for eval tests, including ephemeral tenant schemas.

Provides ``ephemeral_tenant`` — a module-scoped fixture backed by one
session-scoped schema (``tenant_scaletest_<uuid>``) with the full
migration/repair path applied, dropped unconditionally at session end.

Usage::

    def test_my_scale_case(ephemeral_tenant: str) -> None:
        # *ephemeral_tenant* is the raw tenant key, e.g. "scaletest_abc123".
        # The fixture has already set the :func:`set_tenant_key` contextvar
        # so ORM queries inside this test route to the ephemeral schema.
        ...
"""

from __future__ import annotations

import uuid
from collections.abc import Generator

import pytest
from sqlalchemy import text

from airunner_engine.data.tenant import (
    reset_tenant_key,
    set_tenant_key,
    tenant_schema_for_key,
)
from airunner_engine.database.db.engine import create_configured_engine
from airunner_engine.database.session import (
    _db_url,
    _is_postgres,
    _tenant_db_url,
)
from airunner_engine.database.setup_database import setup_database


def _ensure_db_postgres() -> str:
    """Return the database URL, skipping if not PostgreSQL."""
    db_url = _db_url()
    if not _is_postgres(db_url):
        pytest.skip("Scale tests require PostgreSQL with pgvector")
    return db_url


@pytest.fixture(scope="session")
def _ephemeral_tenant_schema() -> Generator[str, None, None]:
    """Create and later destroy an ephemeral tenant schema for one session.

    The schema is fully migrated via :func:`setup_database` so table
    structure (including HNSW indexes) matches production.  On teardown —
    even after a test failure — the schema is unconditionally dropped with
    ``DROP SCHEMA ... CASCADE``, leaving no trace in the persistent dev
    database.
    """
    db_url = _ensure_db_postgres()
    tenant_key = f"scaletest_{uuid.uuid4().hex[:12]}"
    schema_name = tenant_schema_for_key(tenant_key)
    tenant_url = _tenant_db_url(db_url, schema_name)

    try:
        _create_schema(db_url, schema_name)
        setup_database(db_url=tenant_url)
        yield tenant_key
    finally:
        _destroy_schema(db_url, schema_name)


@pytest.fixture(scope="module")
def ephemeral_tenant(
    _ephemeral_tenant_schema: str,
) -> Generator[str, None, None]:
    """Route one module's ORM queries to the ephemeral tenant schema.

    The tenant key is a process-global ContextVar: setting it in a
    session-scoped fixture leaked it into every later test in the
    session, so tests running after the eval suite silently queried
    the ephemeral schema's seeder rows instead of their own data.
    The schema is still created once per session; only the routing
    is narrowed, reset here even after a test failure.  Module (not
    function) scope because the scale suite's module-scoped seeding
    fixtures take this fixture, and a wider scope cannot depend on
    a narrower one.
    """
    token = set_tenant_key(_ephemeral_tenant_schema)
    try:
        yield _ephemeral_tenant_schema
    finally:
        reset_tenant_key(token)


def _create_schema(db_url: str, schema_name: str) -> None:
    """Execute ``CREATE SCHEMA IF NOT EXISTS`` on the base database."""
    engine = create_configured_engine(db_url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(f"CREATE SCHEMA IF NOT EXISTS {schema_name}"),
            )
    finally:
        engine.dispose()


def _destroy_schema(db_url: str, schema_name: str) -> None:
    """Drop *schema_name* with CASCADE, swallowing any errors."""
    engine = create_configured_engine(db_url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    f"DROP SCHEMA IF EXISTS {schema_name} CASCADE",
                ),
            )
    finally:
        engine.dispose()
