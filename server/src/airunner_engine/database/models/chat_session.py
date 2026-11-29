"""Session model — one time-bounded slice of a persistent chatbot thread.

A new session is created automatically when the gap between messages exceeds
SESSION_GAP_HOURS (4 h).  Sessions are invisible to the user; from their
perspective there is one continuous thread per chatbot.

After a session goes cold, a background job generates an episodic summary
(episodic_summary / summary_ready) that is injected into future prompts so
the chatbot retains a narrative memory of past conversations.
"""

from __future__ import annotations

import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Text,
)

from airunner_engine.database.base import BaseModel
from airunner_engine.database.db.dialect_types import json_variant

SESSION_GAP_HOURS = 4


class ChatSession(BaseModel):
    """One time-bounded session within a persistent chatbot
    conversation thread."""

    __tablename__ = "chat_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chatbot_id = Column(
        Integer, ForeignKey("chatbots.id"), nullable=False, index=True
    )
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    started_at = Column(
        DateTime, nullable=False, default=datetime.datetime.utcnow
    )
    last_message_at = Column(
        DateTime, nullable=False, default=datetime.datetime.utcnow
    )
    episodic_summary = Column(Text, nullable=True)
    rolling_summary = Column(Text, nullable=True)
    emotional_weight = Column(Float, nullable=True)
    key_topics = Column(json_variant(), nullable=True)
    summary_ready = Column(Boolean, default=False, nullable=False)


__all__ = ["SESSION_GAP_HOURS", "ChatSession"]
