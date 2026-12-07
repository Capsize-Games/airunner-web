"""Bot-to-bot conversation — a DM exchange between two chatbots."""

from __future__ import annotations

from sqlalchemy import Column, DateTime, ForeignKey, Integer

from airunner_engine.database.base import BaseModel
from airunner_engine.utils.crypto import UserEncryptedText


class BotDirectMessageThread(BaseModel):
    """Stores DM exchanges between two chatbots.

    Messages are stored in the same format as Conversation.value:
    list of {role, content, timestamp, chatbot_id}.
    Role is always "assistant" — both participants are bots.

    ``__tablename__`` keeps its original physical name: renaming it
    would require a migration for a table with no live callers, which
    is not worth doing (plan phase 2, issue #255).
    """

    __tablename__ = "uwu_conversations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chatbot_a_id = Column(
        Integer, ForeignKey("chatbots.id"), nullable=False, index=True
    )
    chatbot_b_id = Column(
        Integer, ForeignKey("chatbots.id"), nullable=False, index=True
    )
    messages = Column(
        UserEncryptedText("bot_dm_threads.messages"),
        nullable=False,
        default=list,
    )
    last_message_at = Column(DateTime, nullable=True)


__all__ = ["BotDirectMessageThread"]
