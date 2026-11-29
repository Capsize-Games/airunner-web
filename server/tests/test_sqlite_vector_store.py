"""SQLite vector-store proofs for the KB cosine query (S1c-3).

The one live pgvector query
(``pgvector_store.similarity_search_by_vector``) is executed
here as the real production function against SQLite engines
from ``create_configured_engine``, with only its
``session_scope`` binding redirected (S1c style). Ranking is
checked against a numpy reference computed independently in
this file from the raw vectors. PostgreSQL is proven at
compile level: the production-built query still renders the
pgvector ``<=>`` operator.
"""

from __future__ import annotations

import numpy as np
import pytest
import sqlalchemy as sa
from langchain_core.documents import Document
from sqlalchemy.dialects import postgresql
from sqlite_substrate_helpers import engine_with as _engine_with
from sqlite_substrate_helpers import session_scope_on as _scope

from airunner_engine.database.models.document import Document as Doc
from airunner_engine.database.models.document_chunk import (
    EMBEDDING_DIM,
    DocumentChunk,
)
from airunner_engine.llm.managers.agent import pgvector_store as store
from airunner_engine.llm.managers.agent.pgvector_store import (
    PgVectorStore,
)
from airunner_engine.llm.managers.agent.vector_search import (
    postgres_query,
)


def _vec(terms: dict[int, float]) -> list[float]:
    """Return one sparse EMBEDDING_DIM vector from axis terms."""
    vector = [0.0] * EMBEDDING_DIM
    for axis, value in terms.items():
        vector[axis] = value
    return vector


QUERY: list[float] = _vec({0: 1.0})
VECTORS: dict[str, list[float]] = {
    "exact": _vec({0: 1.0}),
    "half": _vec({0: 1.0, 1: 1.0}),
    "tilt": _vec({0: 1.0, 1: 3.0}),
    "orth": _vec({1: 1.0}),
    "opposite": _vec({0: -1.0}),
}


class _FakeEmbedding:
    """Map each chunk text to its fixed VECTORS entry."""

    def embed_documents(
        self, texts: list[str], priority: str = "live"
    ) -> list[list[float]]:
        """Return fixed vectors, stripping the passage prefix."""
        del priority
        return [
            VECTORS[text.removeprefix("passage: ")]
            for text in texts
        ]

    def embed_query(
        self, text: str, priority: str = "live"
    ) -> list[float]:
        """Return the fixed query vector for any query text."""
        del priority, text
        return QUERY


def _reference(names: list[str]) -> list[tuple[str, float]]:
    """Return (name, cosine) pairs ranked by independent numpy."""
    query = np.asarray(QUERY, dtype=np.float64)
    matrix = np.asarray(
        [VECTORS[name] for name in names], dtype=np.float64
    )
    denom = np.linalg.norm(matrix, axis=1) * np.linalg.norm(query)
    sims = (matrix @ query) / denom
    order = sorted(
        range(len(names)), key=lambda i: -float(sims[i])
    )
    return [(names[i], float(sims[i])) for i in order]


def _bind(monkeypatch: pytest.MonkeyPatch, engine: sa.Engine) -> None:
    """Redirect the store's session binding onto *engine*."""
    monkeypatch.setattr(
        store, "session_scope", lambda: _scope(engine)
    )


def _parent(engine: sa.Engine) -> int:
    """Insert the parent document row; return its id."""
    with _scope(engine) as session:
        row = Doc(path="/tmp/vector-store-doc.txt")
        session.add(row)
        session.flush()
        return int(row.id)


def _blob_chunk(
    parent: int, doc_id: str, index: int,
    name: str, vector: list[float],
) -> DocumentChunk:
    """Build one chunk row with a float32 BLOB embedding."""
    meta = {"name": name} if doc_id == "doc-a" else {}
    return DocumentChunk(
        document_id=parent,
        doc_id=doc_id,
        chunk_index=index,
        content=name,
        chunk_metadata=meta,
        embedding=np.asarray(vector, dtype=np.float32).tobytes(),
    )


def _seed_blob_chunks(engine: sa.Engine, parent: int) -> None:
    """Insert VECTORS as float32 BLOBs under two doc ids."""
    with _scope(engine) as session:
        for index, (name, vector) in enumerate(VECTORS.items()):
            session.add(
                _blob_chunk(parent, "doc-a", index, name, vector)
            )
        session.add(_blob_chunk(parent, "doc-b", 0, "other", QUERY))


def _search(k: int, doc_ids: list[str] | None = None) -> list:
    """Run the production search for the fixed QUERY vector."""
    return PgVectorStore.similarity_search_by_vector(
        QUERY, k, doc_ids
    )


class TestSqliteSimilaritySearch:
    """Real PgVectorStore search over SQLite BLOB embeddings."""

    def test_ranking_matches_numpy_reference(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Top-k order and scores equal the numpy reference."""
        with _engine_with(Doc, DocumentChunk) as engine:
            _bind(monkeypatch, engine)
            _seed_blob_chunks(engine, _parent(engine))
            self._assert_ranked(_search(k=5, doc_ids=["doc-a"]))

    @staticmethod
    def _assert_ranked(hits: list) -> None:
        """Assert hit contents and scores match the reference."""
        expected = _reference(list(VECTORS))
        assert [h.document.page_content for h in hits] == [
            name for name, _ in expected
        ]
        for hit, (_, sim) in zip(hits, expected):
            assert hit.score == pytest.approx(sim, abs=1e-6)
            name = hit.document.page_content
            assert hit.document.metadata["name"] == name
            assert hit.document.metadata["document_id"] == "doc-a"

    def test_doc_filter_limit_and_empty_cases(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """doc_ids filter, k truncation and k<=0 all hold."""
        with _engine_with(Doc, DocumentChunk) as engine:
            _bind(monkeypatch, engine)
            _seed_blob_chunks(engine, _parent(engine))
            top2 = _search(k=2, doc_ids=["doc-a"])
            contents = [h.document.page_content for h in top2]
            assert contents == ["exact", "half"]
            assert len(_search(k=10)) == 6
            assert _search(k=0) == []
            assert _search(k=3, doc_ids=["doc-missing"]) == []

    def test_add_search_count_delete_round_trip(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Real add writes BLOBs; search/count/delete follow."""
        with _engine_with(Doc, DocumentChunk) as engine:
            _bind(monkeypatch, engine)
            parent = _parent(engine)
            docs = [
                Document(page_content=name, metadata={})
                for name in VECTORS
            ]
            written = PgVectorStore.add_document_chunks(
                parent, "doc-a", _FakeEmbedding(), docs
            )
            assert written == len(VECTORS)
            self._assert_stored_blob(engine)
            assert PgVectorStore.document_chunk_count("doc-a") == 5
            hits = _search(k=1, doc_ids=["doc-a"])
            assert hits[0].document.page_content == "exact"
            assert PgVectorStore.delete_document("doc-a") == 5
            assert PgVectorStore.document_chunk_count("doc-a") == 0

    @staticmethod
    def _assert_stored_blob(engine: sa.Engine) -> None:
        """Assert the exact chunk persisted as float32 bytes."""
        with _scope(engine) as session:
            chunk = (
                session.query(DocumentChunk)
                .filter(DocumentChunk.content == "exact")
                .one()
            )
            assert isinstance(chunk.embedding, bytes)
            restored = np.frombuffer(chunk.embedding, np.float32)
            assert restored.shape == (EMBEDDING_DIM,)
            assert float(restored[0]) == 1.0


class TestPostgresQueryUnchanged:
    """The Postgres branch still compiles to pgvector SQL."""

    def test_production_query_renders_cosine_operator(
        self,
    ) -> None:
        """postgres_query SQL contains <=> under PG dialect."""
        with _engine_with(Doc, DocumentChunk) as engine:
            with _scope(engine) as session:
                query = postgres_query(
                    session, QUERY, k=3, doc_ids=["doc-a"]
                )
                compiled = str(
                    query.statement.compile(
                        dialect=postgresql.dialect(),
                        compile_kwargs={"literal_binds": True},
                    )
                )
            assert "<=>" in compiled
            assert "ORDER BY" in compiled
            assert "LIMIT 3" in compiled
