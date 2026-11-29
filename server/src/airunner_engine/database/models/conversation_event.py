"""Immutable audit-log model for conversation mutations."""

from __future__ import annotations

import datetime
import uuid

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    Text,
)

from airunner_engine.database.base import BaseModel
from airunner_engine.database.db.dialect_types import (
    bigint_variant,
    json_variant,
    uuid_variant,
)


class ConversationEvent(BaseModel):
    """Append-only record of every mutation to a conversation.

    Records are never updated or deleted — they form a permanent
    audit trail.  ``objects.create`` is the only write operation;
    ``.update()`` and ``.delete()`` must never be called on this table.
    """

    __tablename__ = "conversation_events"

    id = Column(bigint_variant(), primary_key=True, autoincrement=True)
    event_id = Column(
        uuid_variant(),
        default=uuid.uuid4,
        unique=True,
        nullable=False,
    )
    chatbot_id = Column(Integer, nullable=False, index=True)
    conversation_id = Column(
        Integer,
        ForeignKey("conversations.id", ondelete="SET NULL"),
        nullable=True,
    )
    session_id = Column(
        Integer,
        ForeignKey("chat_sessions.id", ondelete="SET NULL"),
        nullable=True,
    )
    event_type = Column(Text, nullable=False)
    actor = Column(Text, nullable=False)
    actor_user_id = Column(Integer, nullable=True)
    payload = Column(json_variant(), nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=datetime.datetime.utcnow,
    )
    sequence_num = Column(Integer, nullable=True)


__all__ = ["ConversationEvent"]
