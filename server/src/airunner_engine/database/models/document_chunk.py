"""Service-owned vector store for RAG document chunks.

PostgreSQL stores embeddings as pgvector ``Vector``; SQLite (Local
Node) stores the same embedding as ``float32`` bytes. See
``database/db/dialect_types.py``.
"""

from sqlalchemy import (
    Column,
    ForeignKey,
    Integer,
    String,
    Text,
)

from airunner_engine.database.base import BaseModel
from airunner_engine.database.db.dialect_types import (
    json_variant,
    vector_variant,
)

# Embedding dimension for the active embedding model (intfloat/e5-large).
EMBEDDING_DIM = 1024


class DocumentChunk(BaseModel):
    """One embedded chunk of a knowledge-base document.

    Replaces the legacy on-disk numpy index. On PostgreSQL the
    embedding is a pgvector column queried in SQL; on SQLite it is
    ``float32`` bytes scored in-process (see ``vector_variant``).
    """

    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    # FK to the document registry row this chunk was extracted from.
    document_id = Column(
        Integer,
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Stable per-document hash id used by retrievers to filter active docs.
    doc_id = Column(String, nullable=False, index=True)
    chunk_index = Column(Integer, nullable=False, default=0)
    content = Column(Text, nullable=False)
    chunk_metadata = Column(json_variant(), nullable=True)
    embedding = Column(vector_variant(EMBEDDING_DIM), nullable=False)


__all__ = ["EMBEDDING_DIM", "DocumentChunk"]
