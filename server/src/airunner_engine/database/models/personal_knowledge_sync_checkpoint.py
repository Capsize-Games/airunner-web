"""Durable cursor for the local personal-knowledge synchronizer."""

from __future__ import annotations

import datetime

from sqlalchemy import BigInteger, Column, DateTime, Integer, String, UniqueConstraint

from airunner_engine.database.base import BaseModel


class PersonalKnowledgeSyncCheckpoint(BaseModel):
    """One replay cursor for one system chatbot and source subject."""

    __tablename__ = "personal_knowledge_sync_checkpoints"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chatbot_id = Column(Integer, nullable=False, index=True)
    source_subject = Column(String(128), nullable=False)
    last_change_id = Column(BigInteger, nullable=False, default=0)
    records_applied = Column(Integer, nullable=False, default=0)
    status = Column(String(16), nullable=False, default="pending")
    last_error = Column(String(512), nullable=True)
    last_synced_at = Column(DateTime, nullable=True)
    updated_at = Column(
        DateTime,
        default=datetime.datetime.now,
        onupdate=datetime.datetime.now,
    )

    __table_args__ = (
        UniqueConstraint(
            "chatbot_id",
            "source_subject",
            name="uq_personal_knowledge_sync_chatbot_subject",
        ),
    )


__all__ = ["PersonalKnowledgeSyncCheckpoint"]
