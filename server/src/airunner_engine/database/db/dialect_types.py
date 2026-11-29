"""Dialect-variant column types for the SQLite Local Node (S1a/S1b).

The counts below were re-run on 2026-10-31 over the exact
shipped local extension set (auth, fastsearch and conversation
inspector extensions plus the product configuration), confirmed
in the running deployment environment. Scope counted by content
search over the engine, product server and those extensions,
excluding alembic revisions, migrations and tests:

- Live ``Vector`` columns: 1 (``database/models/document_chunk.py``
  ``embedding``). Live cosine queries: 1
  (``llm/managers/agent/pgvector_store.py`` similarity search); 1
  further ``cosine_distance`` site was dead code in
  ``per_turn_bridge_semantic.py`` (dropped column, fixed with this
  cut by re-pointing at the FHE ``embedding_enc`` path).
- ``JSONB`` columns: 7 in 7 model files (``chat_session``,
  ``conversation_event``, ``document_chunk``, ``email_stats``,
  ``openrouter_model``, ``pipeline_config``, ``post``). Runtime JSON
  operators on them (``->>``, ``jsonb_*``): 0.
- Postgres ``UUID(as_uuid=True)`` columns: 1
  (``conversation_event.event_id``). ``postgresql.ARRAY``: 0.
  ``TSVECTOR``/``to_tsvector``: 0.
- ``pg_insert``/``ON CONFLICT`` statements: 1 in product
  email contacts plus 2
  ``.returning(`` sites. ``with_for_update()``: 8. ``.ilike(``: 8
  live query sites. Alembic revisions: 114 engine + 17 auth.
  ``REQUIRE_POSTGRES`` enforcement in Python: 0 hits.
- Shipped-set delta vs the spike's engine+product+auth scope:
  fastsearch adds 0 Postgres-only hits; conversation inspector
  adds the 2 ``.ilike(`` sites already in the totals above. The
  ``persona``/``social`` extensions are not in the shipped set
  (separate compose services on their own SQLite files).

Each factory below returns a SQLAlchemy type whose PostgreSQL DDL
is byte-identical to the type it replaces; only non-Postgres
dialects see the portable rendering.
"""

from __future__ import annotations

import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as _PgUUID


def json_variant() -> sa.types.TypeEngine:
    """Return JSON storage: ``JSONB`` on Postgres, ``JSON`` elsewhere.

    Values are read and written whole as Python objects (no JSON
    operators in runtime queries, per the counts above), so the
    generic ``JSON`` rendering is behaviour-preserving on SQLite.
    """
    return sa.JSON().with_variant(JSONB(), "postgresql")


def uuid_variant() -> sa.types.TypeEngine:
    """Return a UUID column: native ``UUID`` on Postgres.

    The generic ``Uuid`` type compiles to ``UUID`` on PostgreSQL
    (identical to ``UUID(as_uuid=True)``) and to ``CHAR(32)`` on
    SQLite, converting ``uuid.UUID`` values both ways so Python-side
    ``uuid.uuid4`` defaults keep working unchanged.
    """
    return sa.Uuid(native_uuid=True).with_variant(
        _PgUUID(as_uuid=True), "postgresql"
    )


def bigint_variant() -> sa.types.TypeEngine:
    """Return a bigint key: ``BIGINT`` except ``INTEGER`` on SQLite.

    Only an ``INTEGER`` primary key autoincrements on SQLite (it
    aliases the rowid); a ``BIGINT`` key inserts as NULL and fails
    the NOT NULL constraint. PostgreSQL keeps ``BIGSERIAL``.
    """
    return sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def vector_variant(dimensions: int) -> sa.types.TypeEngine:
    """Return an embedding column: pgvector on Postgres, BLOB else.

    Keeping ``Vector`` as the base type preserves its comparator
    (``cosine_distance``) for the live Postgres query in
    ``pgvector_store``; SQLite stores the same embedding as
    ``float32`` bytes in a ``BLOB`` for in-process scoring.
    """
    return Vector(dimensions).with_variant(sa.LargeBinary(), "sqlite")


__all__ = [
    "bigint_variant",
    "json_variant",
    "uuid_variant",
    "vector_variant",
]
