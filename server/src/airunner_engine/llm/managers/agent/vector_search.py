"""Dialect-aware vector encoding and cosine ranking helpers.

PostgreSQL keeps the pgvector operator query (``<=>``) built by
``postgres_query``; SQLite stores embeddings as ``float32`` bytes
and ranks them in-process with numpy (``rank_by_cosine``). Both
paths order by cosine distance ascending, so the similarity
score is ``1.0 - distance`` on Postgres and the cosine itself
on SQLite. Used only by ``pgvector_store``.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import numpy as np
import sqlalchemy as sa
from sqlalchemy.orm import Query

from airunner_engine.database.models.document_chunk import (
    DocumentChunk,
)


def dialect_name(session: sa.orm.Session) -> str:
    """Return the bound dialect name (e.g. ``postgresql``)."""
    bind = session.get_bind()
    dialect = getattr(bind, "dialect", None)
    if dialect is None:
        dialect = bind.engine.dialect
    return str(dialect.name)


def encode_embedding(
    vector: Sequence[float], dialect: str
) -> object:
    """Encode one embedding for storage on *dialect*.

    SQLite persists ``float32`` bytes in the BLOB variant;
    Postgres keeps the plain list pgvector already accepts.
    """
    if dialect == "sqlite":
        return np.asarray(vector, dtype=np.float32).tobytes()
    return list(vector)


def decode_embedding(stored: object) -> np.ndarray:
    """Decode one stored embedding to a float64 vector."""
    if isinstance(stored, (bytes, bytearray, memoryview)):
        raw = np.frombuffer(bytes(stored), dtype=np.float32)
        return raw.astype(np.float64)
    if isinstance(stored, np.ndarray):
        return stored.astype(np.float64).ravel()
    if isinstance(stored, (list, tuple)):
        return np.asarray(stored, dtype=np.float64).ravel()
    return np.asarray([], dtype=np.float64)


def _cosine(
    query: np.ndarray, query_norm: float, candidate: np.ndarray
) -> float:
    """Return cosine similarity; zero-norm vectors score 0."""
    denom = query_norm * float(np.linalg.norm(candidate))
    if denom == 0.0:
        return 0.0
    return float(np.dot(query, candidate) / denom)


def rank_by_cosine(
    chunks: Sequence[Any],
    query_vector: Sequence[float],
    k: int,
) -> list[tuple[Any, float]]:
    """Rank *chunks* by cosine similarity, best first.

    Rows whose stored dimension differs from the query cannot
    be compared and are skipped. Ties break by chunk id so the
    SQLite order is deterministic; Postgres leaves tie order
    unspecified, which only matters for exactly equal scores.
    """
    query = np.asarray(query_vector, dtype=np.float64).ravel()
    query_norm = float(np.linalg.norm(query))
    scored: list[tuple[Any, float]] = []
    for chunk in chunks:
        vector = decode_embedding(chunk.embedding)
        if vector.size != query.size:
            continue
        scored.append((chunk, _cosine(query, query_norm, vector)))
    scored.sort(key=lambda pair: (-pair[1], pair[0].id or 0))
    return scored[:k]


def postgres_query(
    session: sa.orm.Session,
    query_vector: Sequence[float],
    k: int,
    doc_ids: Sequence[str] | None,
) -> Query:
    """Build the pgvector cosine query without executing it."""
    distance = DocumentChunk.embedding.cosine_distance(
        list(query_vector),
    ).label("distance")
    query = session.query(DocumentChunk, distance)
    if doc_ids:
        query = query.filter(
            DocumentChunk.doc_id.in_(list(doc_ids))
        )
    return query.order_by(distance).limit(k)


def candidate_chunks(
    session: sa.orm.Session,
    doc_ids: Sequence[str] | None,
) -> list[Any]:
    """Load every chunk row the SQLite ranker must score."""
    query = session.query(DocumentChunk)
    if doc_ids:
        query = query.filter(
            DocumentChunk.doc_id.in_(list(doc_ids))
        )
    return query.all()


def json_safe(metadata: dict | None) -> dict:
    """Return a JSON-serializable copy of chunk metadata."""
    if not metadata:
        return {}
    safe: dict[str, Any] = {}
    for key, value in metadata.items():
        try:
            json.dumps(value)
            safe[key] = value
        except (TypeError, ValueError):
            safe[key] = str(value)
    return safe


def replace_chunks(
    session: sa.orm.Session,
    document_id: int | None,
    doc_id: str,
    documents: Sequence[Any],
    vectors: Sequence[Sequence[float]],
) -> int:
    """Replace stored chunks for *doc_id*; return rows written."""
    dialect = dialect_name(session)
    session.query(DocumentChunk).filter(
        DocumentChunk.doc_id == doc_id,
    ).delete(synchronize_session=False)
    rows = [
        DocumentChunk(
            document_id=document_id,
            doc_id=doc_id,
            chunk_index=index,
            content=doc.page_content,
            chunk_metadata=json_safe(doc.metadata),
            embedding=encode_embedding(vector, dialect),
        )
        for index, (doc, vector) in enumerate(
            zip(documents, vectors)
        )
    ]
    session.add_all(rows)
    return len(rows)
