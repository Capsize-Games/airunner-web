"""Vector store for RAG documents (pgvector or SQLite BLOB).

All operations run inside ``session_scope()`` so they are
automatically scoped to the active tenant schema. PostgreSQL
keeps the in-SQL pgvector cosine query; SQLite ranks BLOB
embeddings in-process via ``vector_search``.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable, Sequence
from typing import Any

from langchain_core.documents import Document

from airunner_engine.database.models.document_chunk import (
    DocumentChunk,
)
from airunner_engine.database.session import session_scope
from airunner_engine.llm.managers.agent.vector_search import (
    candidate_chunks,
    dialect_name,
    postgres_query,
    rank_by_cosine,
    replace_chunks,
)

QUERY_PREFIX = "query: "
PASSAGE_PREFIX = "passage: "


class ScoredDocument:
    """Document search hit with cosine-similarity score (1.0 = identical)."""

    def __init__(self, document: Document, score: float) -> None:
        self.document = document
        self.score = score


def _accepts_priority(fn: Callable[..., Any]) -> bool:
    """Return whether *fn* takes a ``priority`` keyword argument.

    ``priority`` selects a lane on the cloud provider's distributed rate
    limiter, so it exists on a project's OpenRouter embedder and on
    nothing else.  Passing it unconditionally broke every standard
    LangChain embeddings object — including ``HuggingFaceEmbeddings``,
    which is what the local/edge path uses — with an unexpected-keyword
    ``TypeError``.

    The parameter belongs to the provider, not to the embedding
    interface, so it is offered rather than required.
    """
    try:
        params = inspect.signature(fn).parameters
    except (TypeError, ValueError):
        # Builtins and some C extensions have no introspectable
        # signature; assume the narrower interface.
        return False
    if "priority" in params:
        return True
    return any(
        p.kind is inspect.Parameter.VAR_KEYWORD for p in params.values()
    )


def _call_embedder(
    fn: Callable[..., Any], arg: Any, priority: str
) -> Any:
    """Call *fn* with *priority* only if it can take it."""
    if _accepts_priority(fn):
        return fn(arg, priority=priority)
    return fn(arg)


def embed_passages(
    embedding_model: Any,
    texts: Sequence[str],
    priority: str = "live",
) -> list[list[float]]:
    """Embed document chunks with the e5 ``passage:`` prefix."""
    prefixed = [f"{PASSAGE_PREFIX}{text}" for text in texts]
    return _call_embedder(
        embedding_model.embed_documents, prefixed, priority
    )


def embed_query(
    embedding_model: Any,
    text: str,
    priority: str = "live",
) -> list[float]:
    """Embed a search query with the e5 ``query:`` prefix."""
    return _call_embedder(
        embedding_model.embed_query, f"{QUERY_PREFIX}{text}", priority
    )


def embed_texts(
    embedding_model: Any,
    texts: list[str],
    priority: str = "live",
) -> list[list[float]]:
    """Embed a batch of texts without prefix."""
    return _call_embedder(
        embedding_model.embed_documents, texts, priority
    )


def _with_doc_id(chunk: Any) -> dict:
    """Return a metadata dict that includes the chunk's document ID."""
    meta = dict(chunk.chunk_metadata) if chunk.chunk_metadata else {}
    meta["chunk_id"] = chunk.id
    meta["document_id"] = chunk.doc_id or ""
    return meta


def _scored(chunk: Any, score: float) -> ScoredDocument:
    """Wrap one chunk row as a scored search hit."""
    document = Document(
        page_content=chunk.content,
        metadata=_with_doc_id(chunk),
    )
    return ScoredDocument(document=document, score=score)


class PgVectorStore:
    """Tenant-scoped vector store over the ``document_chunks`` table."""

    @staticmethod
    def add_document_chunks(
        document_id: int | None,
        doc_id: str,
        embedding_model: Any,
        documents: Sequence[Document],
    ) -> int:
        """Embed and persist chunks for one document.

        Existing rows for ``doc_id`` are removed first so re-indexing is
        idempotent.  Returns the number of chunks written.
        """
        texts = [
            doc.page_content
            for doc in documents
            if doc.page_content.strip()
        ]
        kept = [doc for doc in documents if doc.page_content.strip()]
        if not texts:
            return 0
        vectors = embed_passages(embedding_model, texts)
        with session_scope() as session:
            return replace_chunks(
                session, document_id, doc_id, kept, vectors
            )

    @staticmethod
    def similarity_search_by_vector(
        query_vector: Sequence[float],
        k: int,
        doc_ids: Sequence[str] | None = None,
    ) -> list[ScoredDocument]:
        """Return the ``k`` nearest chunks by cosine distance."""
        if k <= 0:
            return []
        with session_scope() as session:
            if dialect_name(session) == "postgresql":
                rows = postgres_query(
                    session, query_vector, k, doc_ids
                ).all()
                return [
                    _scored(chunk, 1.0 - float(dist))
                    for chunk, dist in rows
                ]
            chunks = candidate_chunks(session, doc_ids)
            ranked = rank_by_cosine(chunks, query_vector, k)
            return [_scored(chunk, score) for chunk, score in ranked]

    @classmethod
    def similarity_search(
        cls,
        query: str,
        embedding_model: Any,
        k: int,
        doc_ids: Sequence[str] | None = None,
    ) -> list[ScoredDocument]:
        """Embed ``query`` and return the ``k`` nearest chunks."""
        query_vector = embed_query(embedding_model, query)
        return cls.similarity_search_by_vector(query_vector, k, doc_ids)

    @staticmethod
    def delete_document(doc_id: str) -> int:
        """Remove all chunks for one document.  Returns rows deleted."""
        with session_scope() as session:
            return (
                session.query(DocumentChunk)
                .filter(DocumentChunk.doc_id == doc_id)
                .delete(synchronize_session=False)
            )

    @staticmethod
    def document_chunk_count(doc_id: str) -> int:
        """Return the number of stored chunks for one document."""
        with session_scope() as session:
            return (
                session.query(DocumentChunk)
                .filter(DocumentChunk.doc_id == doc_id)
                .count()
            )
