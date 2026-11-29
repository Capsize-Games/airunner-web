"""Tests for the SQLite Local Node substrate (S1a/S1b cut).

Covers the dialect-variant column types and the squashed-baseline
core schema: creation, WAL/busy-timeout pragmas, 0600 file
permissions, and a conversation + document-chunk round-trip.

The PostgreSQL proof is full ``CreateTable`` string equality: for
each of the 7 variant tables the expected DDL is compiled from a
shadow table rebuilt in-test with the plain pre-variant Postgres
types (``JSONB``, ``UUID(as_uuid=True)``, pgvector ``Vector``,
``BigInteger``), so any variant change to the Postgres rendering
fails here instead of passing a fragment check.
"""

from __future__ import annotations

import stat
import uuid
from pathlib import Path

import numpy as np
import pytest
import sqlalchemy as sa
from cryptography.fernet import Fernet
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.orm import sessionmaker
from sqlalchemy.schema import CreateTable
from sqlite_substrate_helpers import pg_ddl as _pg_ddl
from sqlite_substrate_helpers import plain_pg_table as _plain_pg_table

from airunner_engine.database.models.chat_session import ChatSession
from airunner_engine.database.models.chatbot import Chatbot
from airunner_engine.database.models.conversation import Conversation
from airunner_engine.database.models.conversation_event import (
    ConversationEvent,
)
from airunner_engine.database.models.document import Document
from airunner_engine.database.models.document_chunk import (
    EMBEDDING_DIM,
    DocumentChunk,
)
from airunner_engine.database.models.email_stats import EmailStats
from airunner_engine.database.models.openrouter_model import (
    OpenRouterModel,
)
from airunner_engine.database.models.pipeline_config import (
    PipelineConfig,
)
from airunner_engine.database.models.post import Post
from airunner_engine.database.models.user import User
from airunner_engine.database.sqlite_baseline import (
    CORE_TABLE_NAMES,
    init_sqlite_database,
)
from airunner_engine.utils.crypto.dek_cache import dek_scope


def _sqlite_ddl(model: type) -> str:
    """Return whitespace-normalized SQLite DDL for one model."""
    ddl = CreateTable(model.__table__).compile(dialect=sqlite.dialect())
    return " ".join(str(ddl).split())


# The 7 tables whose columns carry dialect variants (S1a census in
# ``database/db/dialect_types.py``): 7 JSONB, 1 UUID, 1 Vector,
# 1 bigint primary key.
VARIANT_MODELS: tuple[type, ...] = (
    ChatSession,
    ConversationEvent,
    DocumentChunk,
    EmailStats,
    OpenRouterModel,
    PipelineConfig,
    Post,
)


class TestPostgresDdlUnchanged:
    """Variant types must leave PostgreSQL DDL byte-identical."""

    @pytest.mark.parametrize(
        "model",
        VARIANT_MODELS,
        ids=[m.__tablename__ for m in VARIANT_MODELS],
    )
    def test_full_ddl_matches_plain_pg_types(self, model: type) -> None:
        """Full CreateTable DDL equals the plain-PG rebuild."""
        assert _pg_ddl(model.__table__) == _pg_ddl(
            _plain_pg_table(model)
        )

    def test_plain_rebuild_really_uses_pg_types(self) -> None:
        """The expected side is plain PG, not an echo of variants."""
        ddl = _pg_ddl(_plain_pg_table(DocumentChunk))
        assert "embedding VECTOR(1024) NOT NULL" in ddl
        assert "chunk_metadata JSONB" in ddl
        event_ddl = _pg_ddl(_plain_pg_table(ConversationEvent))
        assert "event_id UUID NOT NULL" in event_ddl
        assert "id BIGSERIAL NOT NULL" in event_ddl

    def test_cosine_distance_still_available(self) -> None:
        """The live pgvector query comparator survives variants."""
        expr = DocumentChunk.embedding.cosine_distance([0.1, 0.2])
        compiled = str(
            expr.compile(
                dialect=postgresql.dialect(),
                compile_kwargs={"literal_binds": True},
            )
        )
        assert "<=>" in compiled


class TestSqliteDdlVariants:
    """The same models must render portable types on SQLite."""

    def test_document_chunks_sqlite_ddl(self) -> None:
        """Embeddings render as BLOB, metadata as JSON on SQLite."""
        ddl = _sqlite_ddl(DocumentChunk)
        assert "embedding BLOB NOT NULL" in ddl
        assert "chunk_metadata JSON" in ddl
        assert "VECTOR" not in ddl
        assert "JSONB" not in ddl

    def test_conversation_events_sqlite_ddl(self) -> None:
        """Event ids render as CHAR(32), payload as JSON."""
        ddl = _sqlite_ddl(ConversationEvent)
        assert "event_id CHAR(32) NOT NULL" in ddl
        assert "payload JSON NOT NULL" in ddl
        assert "id INTEGER NOT NULL" in ddl


def _seed_core(session: sa.orm.Session) -> dict[str, int]:
    """Insert one user/chatbot/conversation/document graph."""
    user = User(username="substrate-tester")
    bot = Chatbot(name="SubstrateBot", botname="Sub")
    session.add_all([user, bot])
    session.flush()
    conv = Conversation(
        value=[{"name": "User", "content": "hello substrate"}],
        chatbot_id=bot.id,
        chatbot_name="Sub",
        user_id=user.id,
        user_name="substrate-tester",
    )
    doc = Document(path="/tmp/substrate-doc.txt")
    session.add_all([conv, doc])
    session.flush()
    return {"bot": bot.id, "conv": conv.id, "doc": doc.id}


def _seed_chunk(session: sa.orm.Session, doc_id: int) -> bytes:
    """Insert one chunk with a known float32 embedding; return it."""
    vector = np.linspace(0.0, 1.0, EMBEDDING_DIM, dtype=np.float32)
    blob = vector.tobytes()
    session.add(
        DocumentChunk(
            document_id=doc_id,
            doc_id="doc-hash-1",
            chunk_index=0,
            content="chunk body",
            chunk_metadata={"source": "substrate-test"},
            embedding=blob,
        )
    )
    return blob


class TestSqliteBaseline:
    """The squashed core schema creates and round-trips on SQLite."""

    def test_schema_creates_with_pragmas_and_perms(
        self, tmp_path: Path
    ) -> None:
        """Core tables exist; WAL + busy_timeout + 0600 hold."""
        db_path = tmp_path / "node" / "airunner.db"
        engine = init_sqlite_database(db_path)
        try:
            names = set(sa.inspect(engine).get_table_names())
            assert set(CORE_TABLE_NAMES) <= names
            with engine.connect() as conn:
                mode = conn.exec_driver_sql("PRAGMA journal_mode").scalar_one()
                busy = conn.exec_driver_sql("PRAGMA busy_timeout").scalar_one()
            assert mode == "wal"
            assert busy == 5000
            perms = stat.S_IMODE(db_path.stat().st_mode)
            assert perms == 0o600
        finally:
            engine.dispose()

    def test_conversation_and_chunk_round_trip(self, tmp_path: Path) -> None:
        """Conversation decrypts; chunk vector returns as BLOB."""
        engine = init_sqlite_database(tmp_path / "airunner.db")
        dek = Fernet.generate_key()
        try:
            ids, blob = self._write(engine, dek)
            self._read(engine, dek, ids, blob)
        finally:
            engine.dispose()

    @staticmethod
    def _write(engine: sa.Engine, dek: bytes) -> tuple[dict, bytes]:
        """Write the seed graph plus chunk/session/event rows."""
        factory = sessionmaker(bind=engine)
        with dek_scope(dek), factory() as session:
            ids = _seed_core(session)
            blob = _seed_chunk(session, ids["doc"])
            session.add(
                ChatSession(chatbot_id=ids["bot"], key_topics=["a", "b"])
            )
            session.add(
                ConversationEvent(
                    chatbot_id=ids["bot"],
                    conversation_id=ids["conv"],
                    event_type="message_appended",
                    actor="user",
                    payload={"count": 1},
                )
            )
            session.commit()
        return ids, blob

    @staticmethod
    def _read(engine: sa.Engine, dek: bytes, ids: dict, blob: bytes) -> None:
        """Read the seed graph back and assert stored values."""
        factory = sessionmaker(bind=engine)
        with dek_scope(dek), factory() as session:
            conv = session.get(Conversation, ids["conv"])
            assert conv is not None
            assert conv.value[0]["content"] == "hello substrate"
            chunk = session.query(DocumentChunk).one()
            assert chunk.embedding == blob
            restored = np.frombuffer(chunk.embedding, np.float32)
            assert restored.shape == (EMBEDDING_DIM,)
            assert chunk.chunk_metadata == {"source": "substrate-test"}
            event = session.query(ConversationEvent).one()
            assert isinstance(event.event_id, uuid.UUID)
            assert event.payload == {"count": 1}
            chat_session = session.query(ChatSession).one()
            assert chat_session.key_topics == ["a", "b"]
