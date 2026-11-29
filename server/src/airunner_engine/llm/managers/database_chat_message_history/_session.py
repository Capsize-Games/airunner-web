"""Conversation session lifecycle: load, create, rollback.

Moved verbatim from the former monolithic
``database_chat_message_history.py`` module.
"""

from typing import Any

from airunner_engine.conversations.conversation_summary_helpers import (
    first_user_message_from_messages,
)
from airunner_engine.database.conversation_locks import (
    conversation_write_lock,
)
from airunner_engine.database.models.conversation import Conversation


class DatabaseChatMessageSessionMixin:
    """Conversation loading/creation and orphan-message rollback."""

    def _load_conversation(self) -> None:
        """Load the conversation from database or create a new one."""
        try:
            if self.conversation_id:
                # Load specific conversation
                self._conversation = Conversation.objects.get(self.conversation_id)
            else:
                self._conversation = self._get_or_create_conversation()

            if self._conversation:
                self.conversation_id = self._conversation.id
                self.logger.info(f"Loaded conversation ID: {self.conversation_id}")
            else:
                self.logger.warning("Failed to load or create conversation")

        except Exception as e:
            # DataEncryptionError means the user's DEK cache expired —
            # silently swallowing it would hide the problem from the
            # RPC error handler, so the client never forces re-auth.
            from airunner_engine.utils.crypto.data_encryption import (
                DataEncryptionError,
            )

            if isinstance(e, DataEncryptionError):
                raise
            self.logger.exception("Error loading conversation")

    def _get_or_create_conversation(self):
        """Load the current conversation or create a new one."""
        conversations = Conversation.objects.filter_by(current=True)
        if conversations:
            return conversations[0]
        conversation = Conversation.create()
        if conversation:
            self.conversation_id = conversation.id
            Conversation.make_current(self.conversation_id)
        return conversation

    def _append_value_entry(self, objects: Any, entry: dict) -> bool:
        """Reload, append *entry*, and persist; refresh local state.

        The reload and the write run under the conversation's write
        lock so two interleaved writers cannot lose each other's
        entries.  Returns whether the entry reached the database.
        """
        with conversation_write_lock(self.conversation_id):
            fresh = objects.get(self.conversation_id)
            if fresh is None or not isinstance(fresh.value, list):
                self.logger.error(
                    "Cannot append entry: conversation %s did not "
                    "reload",
                    self.conversation_id,
                )
                return False
            values = [*fresh.value, entry]
            if not objects.update(self.conversation_id, value=values):
                self.logger.error(
                    "Failed to persist appended entry for "
                    "conversation %s",
                    self.conversation_id,
                )
                return False
            self._conversation.value = values
            return True

    def add_metadata_entry(self, entry: dict) -> bool:
        """Append a metadata entry to the conversation and persist it.

        Follows the same append-and-persist pattern used internally by
        ``add_message()`` for ``tool_calls`` and ``tool_result``
        entries.  Callers should set ``metadata_type`` on *entry* so
        the ``messages`` property filters it from LLM context.

        Returns whether the entry reached the database.
        """
        if self._conversation is None:
            return False
        return self._append_value_entry(Conversation.objects, entry)

    def trim_orphaned_user_message(self) -> None:
        """Remove a trailing user message with no assistant response.

        Public entry point for callers that detect a failed reply and
        need to roll back the already-persisted user turn.  Safe to
        call when there is no orphaned message — does nothing.
        """
        self._load_conversation()
        self._trim_orphaned_user_message()

    def _trim_orphaned_user_message(self) -> None:
        """Remove a trailing user message with no assistant response."""
        if not self._conversation:
            return
        with conversation_write_lock(self.conversation_id):
            fresh = Conversation.objects.get(self.conversation_id)
            value = fresh.value if fresh is not None else None
            if not isinstance(value, list) or not value:
                return
            self._pop_orphaned_user_message(value)

    def _pop_orphaned_user_message(self, value: list) -> None:
        """Pop a trailing user message from *value* and persist it."""
        for i in range(len(value) - 1, -1, -1):
            msg = value[i]
            if not isinstance(msg, dict):
                continue
            if self._is_metadata_entry(msg):
                continue
            if msg.get("role") == "user":
                self._persist_orphan_pop(value, i)
            break

    def _persist_orphan_pop(self, value: list, index: int) -> None:
        """Pop ``value[index]`` and persist the trimmed list."""
        self.logger.info(
            "Trimming orphaned user message from conversation %s",
            self.conversation_id,
        )
        value.pop(index)
        self._conversation.value = value
        self._conversation.first_user_message = (
            first_user_message_from_messages(value)
        )
        if not Conversation.objects.update(
            self.conversation_id,
            value=value,
            first_user_message=self._conversation.first_user_message,
        ):
            self.logger.error(
                "Failed to persist orphan trim for conversation %s",
                self.conversation_id,
            )
