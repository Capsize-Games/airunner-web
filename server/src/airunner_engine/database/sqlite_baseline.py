"""Squashed SQLite baseline for the Local Node core schema.

Fresh Local Nodes never replay the 114-revision Postgres Alembic
chain (``S0_SUBSTRATE_SPIKE.md`` sections 1.5 and 2.3). Instead the
core conversation/account tables are created directly from ORM
metadata whose Postgres-only column types carry SQLite variants
(see ``database/db/dialect_types.py`` for the S1a counts behind
this). This module is not wired into any runtime default yet: the
shipped server keeps starting on PostgreSQL exactly as before.

File handling follows the airunnerdesktop services precedent
(``database/setup_database.py`` there): the parent directory is
created user-only and the database file is restricted to ``0600``
after creation. WAL, ``busy_timeout`` and foreign-key enforcement
come from ``create_configured_engine``.
"""

from __future__ import annotations

import os
from pathlib import Path

import sqlalchemy as sa

from airunner_engine.database.db.engine import (
    create_configured_engine,
)

# Core local-node tables in foreign-key dependency order. This is
# the conversation/account path the substrate spike names (plus the
# document registry that ``document_chunks`` references); wider
# table groups join the baseline with their own slices.
CORE_TABLE_NAMES: tuple[str, ...] = (
    "users",
    "voice_settings",
    "chatbots",
    "conversations",
    "summaries",
    "chat_sessions",
    "conversation_turns",
    "conversation_events",
    "documents",
    "document_chunks",
)


def _ensure_private_directory(path: Path) -> None:
    """Create one directory with best-effort user-only permissions."""
    os.makedirs(path, exist_ok=True, mode=0o700)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass


def _restrict_file_permissions(path: Path) -> None:
    """Best-effort chmod 0600 on the SQLite database file."""
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _account_models() -> tuple[type, ...]:
    """Return the account-side core models in baseline order."""
    from airunner_engine.database.models.chatbot import Chatbot
    from airunner_engine.database.models.user import User
    from airunner_engine.database.models.voice_settings import (
        VoiceSettings,
    )

    return (User, VoiceSettings, Chatbot)


def _conversation_models() -> tuple[type, ...]:
    """Return the conversation-side core models in order."""
    from airunner_engine.database.models.chat_session import ChatSession
    from airunner_engine.database.models.conversation import Conversation
    from airunner_engine.database.models.conversation_event import (
        ConversationEvent,
    )
    from airunner_engine.database.models.conversation_turn import (
        ConversationTurn,
    )
    from airunner_engine.database.models.summary import Summary

    return (
        Conversation,
        Summary,
        ChatSession,
        ConversationTurn,
        ConversationEvent,
    )


def _document_models() -> tuple[type, ...]:
    """Return the document-side core models in baseline order."""
    from airunner_engine.database.models.document import Document
    from airunner_engine.database.models.document_chunk import (
        DocumentChunk,
    )

    return (Document, DocumentChunk)


def _core_models() -> tuple[type, ...]:
    """Return the core model classes in baseline order."""
    return _account_models() + _conversation_models() + _document_models()


def _core_tables() -> list[sa.Table]:
    """Return the registered core tables, failing on any gap."""
    tables = [model.__table__ for model in _core_models()]
    names = tuple(table.name for table in tables)
    if names != CORE_TABLE_NAMES:
        raise RuntimeError(
            f"Core table order drift: {names} != {CORE_TABLE_NAMES}"
        )
    return tables


def create_core_schema(engine: sa.Engine) -> None:
    """Create the core Local Node tables on one SQLite engine."""
    from airunner_engine.database.base import Base

    Base.metadata.create_all(engine, tables=_core_tables())


def init_sqlite_database(db_path: str | Path) -> sa.Engine:
    """Create the core schema in one SQLite file; return its engine.

    The parent directory is created user-only and the database
    file (plus any WAL sidecars already present) is restricted to
    ``0600`` once the schema exists.
    """
    path = Path(db_path)
    if str(path.parent):
        _ensure_private_directory(path.parent)
    engine = create_configured_engine(f"sqlite:///{path}")
    create_core_schema(engine)
    _restrict_file_permissions(path)
    for suffix in ("-wal", "-shm"):
        sidecar = Path(f"{path}{suffix}")
        if sidecar.exists():
            _restrict_file_permissions(sidecar)
    return engine


__all__ = [
    "CORE_TABLE_NAMES",
    "create_core_schema",
    "init_sqlite_database",
]
