"""Unit tests for EncryptedText, newly encrypted models, and migration."""

from __future__ import annotations

import pytest
from alembic.script import ScriptDirectory
from cryptography.fernet import Fernet

from airunner_engine.utils.crypto import EncryptedText, UserEncryptedText
from airunner_engine.utils.crypto.data_encryption import (
    DataEncryptionError,
    generate_fernet_key,
)
from airunner_engine.utils.crypto.dek_cache import dek_scope
from airunner_engine.utils.crypto.user_envelope import generate_dek


class TestEncryptedTextType:
    """Server-key AEAD column protects daemon/public tables with AAD."""

    def test_round_trip_and_aad_isolation(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(
            "AIRUNNER_DATA_ENCRYPTION_KEYS", generate_fernet_key()
        )
        col_a = EncryptedText("push_subscriptions.auth")
        col_b = EncryptedText("discord_gateway_message_logs.reply_text")

        ct = col_a.process_bind_param("secret-push-auth", None)
        assert ct is not None and ct.startswith("air2:")
        assert "secret-push-auth" not in ct
        assert col_a.process_result_value(ct, None) == "secret-push-auth"
        with pytest.raises(DataEncryptionError):
            col_b.process_result_value(ct, None)

    def test_refuses_plaintext_downgrade_by_default(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv(
            "AIRUNNER_DATA_ENCRYPTION_KEYS", generate_fernet_key()
        )
        monkeypatch.delenv(
            "AIRUNNER_ALLOW_LEGACY_PLAINTEXT_READ", raising=False
        )
        col = EncryptedText("push_subscriptions.auth")
        with pytest.raises(DataEncryptionError):
            col.process_result_value("injected-plaintext", None)

    def test_reads_legacy_fernet_token(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        key = generate_fernet_key()
        monkeypatch.setenv("AIRUNNER_DATA_ENCRYPTION_KEYS", key)
        legacy = Fernet(key.encode("utf-8")).encrypt(b"old-secret").decode()
        col = EncryptedText("push_subscriptions.auth")
        assert col.process_result_value(legacy, None) == "old-secret"


class TestNewlyEncryptedModelColumns:
    """Verify all newly hardened ORM columns declare AEAD types + AAD."""

    def test_user_encrypted_framework_columns(self) -> None:
        from airunner_engine.database.models.bot_direct_message_thread import (
            BotDirectMessageThread,
        )
        from airunner_engine.database.models.chat_session import ChatSession
        from airunner_engine.database.models.curiosity_question import (
            CuriosityQuestion,
        )
        from airunner_engine.database.models.email_contact import EmailContact
        from airunner_engine.database.models.mood_history import MoodHistory
        from airunner_engine.database.models.post import Post
        from airunner_engine.database.models.relationship import Relationship

        cols = (
            ChatSession.__table__.c.episodic_summary,
            ChatSession.__table__.c.rolling_summary,
            ChatSession.__table__.c.key_topics,
            CuriosityQuestion.__table__.c.entity,
            CuriosityQuestion.__table__.c.missing,
            CuriosityQuestion.__table__.c.question,
            MoodHistory.__table__.c.reason,
            Relationship.__table__.c.private_thoughts,
            BotDirectMessageThread.__table__.c.messages,
            Post.__table__.c.content,
            Post.__table__.c.context_snapshot,
            EmailContact.__table__.c.display_name,
        )
        for col in cols:
            assert isinstance(col.type, UserEncryptedText), col.name
            assert col.type._aad_context, col.name

    def test_user_and_server_encrypted_product_columns(self) -> None:
        from projects.uwuchat.server.models import (
            discord_gateway_message_log as _dg_log,
        )
        from projects.uwuchat.server.models.calendar_event import (
            CalendarEvent,
        )

        from airunner_engine.database.models.push_subscription import (
            PushSubscription,
        )
        DiscordGatewayMessageLog = _dg_log.DiscordGatewayMessageLog
        from projects.uwuchat.server.models.goal import Goal
        from projects.uwuchat.server.models.journal_entry import JournalEntry
        from projects.uwuchat.server.models.task import Task

        for col in (
            JournalEntry.__table__.c.body,
            Task.__table__.c.description,
            Goal.__table__.c.description,
            CalendarEvent.__table__.c.description,
        ):
            assert isinstance(col.type, UserEncryptedText), col.name
            assert col.type._aad_context, col.name

        for col in (
            PushSubscription.__table__.c.auth,
            DiscordGatewayMessageLog.__table__.c.incoming_text,
            DiscordGatewayMessageLog.__table__.c.reply_text,
        ):
            assert isinstance(col.type, EncryptedText), col.name
            assert col.type._aad_context, col.name

    def test_json_columns_round_trip_through_user_encrypted_text(self) -> None:
        dek = generate_dek()
        col = UserEncryptedText("chat_sessions.key_topics")
        sample = ["quantum cryptography", "coffee"]
        with dek_scope(dek):
            ct = col.process_bind_param(sample, None)
            assert ct is not None and ct.startswith("air2:")
            assert "quantum" not in ct
            assert col.process_result_value(ct, None) == sample

    def test_alembic_core_graph_loads_new_revision(self) -> None:
        sd = ScriptDirectory("server/src/airunner_engine/database/alembic")
        rev = sd.get_revision("f2b3c13e6a31")
        assert rev is not None
        assert rev.down_revision == "f2b3c13e6a30"
