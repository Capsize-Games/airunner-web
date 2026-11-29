"""Tests for the conversation-list query (issue #101).

Verifies that ``ConversationHistoryManager.list_conversations``:

- pushes ``ORDER BY`` / ``LIMIT`` into SQL instead of fetching the
  whole table and sorting/truncating in Python,
- never selects or decrypts ``Conversation.value`` (the full message
  history blob),
- renders ``first_user_message`` from its stored column rather than
  parsing the decrypted history blob,
- no longer emits ``message_count`` (unused by every consumer).

The SQL-shape test is DB-backed (``functional`` marker, skips when no
PostgreSQL is configured) so the compiled statement is the real one.
"""

from __future__ import annotations

import datetime
import os
import uuid
from collections.abc import Iterator
from unittest.mock import MagicMock, patch

import pytest
from sqlalchemy import event

from airunner_services.conversations.conversation_history_manager import (
    ConversationHistoryManager,
)
from airunner_services.conversations.conversation_summary_helpers import (
    format_conversation_payload,
)
from airunner_services.data.tenant import tenant_scope
from airunner_services.database.models.conversation import Conversation
from airunner_services.database.session import (
    _get_engine,
    reset_engine,
    session_scope,
)

pytestmark = [pytest.mark.functional]


def _fresh_tenant_key() -> str:
    """Return a unique tenant key for a scratch test schema."""
    return f"convlist_{uuid.uuid4().hex[:12]}"


def _drop_schema(tenant_key: str) -> None:
    """Drop the scratch tenant schema identified by *tenant_key*."""
    from airunner_services.data.tenant import tenant_schema_for_key
    from airunner_services.database.db.engine import create_configured_engine
    from airunner_services.database.session import _tenant_db_url

    schema = tenant_schema_for_key(tenant_key)
    db_url = os.environ.get("AIRUNNER_DATABASE_URL", "")
    if not db_url:
        return
    tenant_url = _tenant_db_url(db_url, schema)
    engine = create_configured_engine(tenant_url)
    try:
        from sqlalchemy import text

        with engine.begin() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
    finally:
        engine.dispose()


@pytest.fixture()
def _db(monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    """Ensure a PostgreSQL test database is reachable.

    Activates a throwaway per-user DEK for the whole test:
    Conversation.value and first_user_message are
    UserEncryptedText columns, which fail closed on write (and
    cannot decrypt on read) without a DEK in context in a
    multi-tenant deployment.
    """
    db_url = os.environ.get(
        "AIRUNNER_TEST_DATABASE_URL",
        os.environ.get("AIRUNNER_DATABASE_URL"),
    )
    if not db_url:
        pytest.skip("No test database configured (AIRUNNER_TEST_DATABASE_URL)")
    if not db_url.startswith("postgres"):
        pytest.skip("Conversation-list query tests require PostgreSQL")
    monkeypatch.setenv("AIRUNNER_DATABASE_URL", db_url)
    monkeypatch.setenv("AIRUNNER_DB_TENANCY", "multi")
    reset_engine()

    from airunner_services.database.setup_database import setup_database

    try:
        setup_database()
    except Exception as exc:  # pragma: no cover — env dependent
        pytest.skip(f"Database unavailable: {exc}")
    from cryptography.fernet import Fernet

    from airunner_engine.utils.crypto.dek_cache import dek_scope

    with dek_scope(Fernet.generate_key()):
        yield db_url


def test_list_conversations_sql_shape_and_payload(_db: str) -> None:
    """The list query must ORDER BY + LIMIT in SQL and never select value."""
    tenant = _fresh_tenant_key()
    captured: list[str] = []

    def _capture(conn, cursor, statement, parameters, context, executemany):
        del conn, cursor, parameters, context, executemany
        if "from conversations" in statement.lower():
            captured.append(statement)

    engine = _get_engine("__shared__")
    event.listen(engine, "before_cursor_execute", _capture)
    try:
        with tenant_scope(tenant):
            # Five conversations; the stored first_user_message column
            # intentionally differs from the value blob's first message
            # so the test proves the payload reads the column, not the
            # decrypted history.
            with session_scope() as session:
                for i in range(5):
                    session.add(
                        Conversation(
                            title=f"conv-{i}",
                            value=[
                                {"role": "user", "content": "stale"},
                            ],
                            first_user_message=f"label-{i}",
                            user_name="u",
                            chatbot_name="b",
                            updated_at=datetime.datetime(
                                2026, 8, 1, 0, i, 0,
                                tzinfo=datetime.timezone.utc,
                            ),
                        )
                    )
                session.flush()

            rows = ConversationHistoryManager().list_conversations(limit=2)

        list_sql = " ".join(captured).lower()
        assert "order by" in list_sql, f"SQL missing ORDER BY:\n{list_sql}"
        assert "limit" in list_sql, f"SQL missing LIMIT:\n{list_sql}"
        assert "conversations.first_user_message" in list_sql, (
            f"SQL missing first_user_message column:\n{list_sql}"
        )
        assert "conversations.value" not in list_sql, (
            "list_conversations must not select/decrypt Conversation.value:\n"
            f"{list_sql}"
        )

        # Bounded: 2 returned out of 5 stored.
        assert len(rows) == 2, f"Expected 2 rows, got {len(rows)}"
        # Newest first (updated_at DESC).
        assert rows[0]["title"] == "conv-4"
        assert rows[1]["title"] == "conv-3"
        # Payload reads the stored column, not the value blob.
        assert rows[0]["first_user_message"] == "label-4", (
            "first_user_message must come from the stored column"
        )
        # message_count was dropped from the list payload (unused).
        assert "message_count" not in rows[0]
    finally:
        event.remove(engine, "before_cursor_execute", _capture)
        _drop_schema(tenant)


def test_format_conversation_payload_reads_stored_column() -> None:
    """format_conversation_payload never touches Conversation.value."""
    fake_row = MagicMock()
    fake_row.id = 1
    fake_row.title = "t"
    fake_row.first_user_message = "hello from column"
    fake_row.current = False
    fake_row.created_at = None
    fake_row.updated_at = None
    fake_row.chatbot_id = None
    fake_row.chatbot_name = ""
    fake_row.user_id = None
    fake_row.user_name = ""
    fake_row.user_data = None
    # Deliberately no ``value`` attribute — reading it would raise.

    payload = format_conversation_payload(fake_row, "summary text")

    assert payload["first_user_message"] == "hello from column"
    assert payload["summary"] == "summary text"
    assert "message_count" not in payload
    # No access to Conversation.value happened.
    fake_row.value.assert_not_called()  # type: ignore[attr-defined]


def _mocked_history(
    conversation_id: int,
    first_user_message: str | None,
) -> tuple[object, MagicMock, MagicMock]:
    """Build a history over mocked Conversation.objects doubles.

    Returns (history, conv_objects, fake_update). The reload in
    _append_value_entry requires objects.get to return a row
    whose value is a list; chatbot_id stays None so the real
    event-recorder DB write is skipped.
    """
    from airunner_services.llm.managers.database_chat_message_history import (
        DatabaseChatMessageHistory,
    )

    history = DatabaseChatMessageHistory.__new__(
        DatabaseChatMessageHistory
    )
    history.ephemeral = False
    history.call_chain_id = None
    history.conversation_id = conversation_id
    history.logger = MagicMock()
    conv = MagicMock()
    conv.id = conversation_id
    conv.value = []
    conv.first_user_message = first_user_message
    conv.user_name = "User"
    conv.chatbot_id = None
    history._conversation = conv
    history._load_conversation = MagicMock()
    fresh = MagicMock()
    fresh.value = []
    fake_update = MagicMock(return_value=True)
    conv_objects = MagicMock()
    conv_objects.get = MagicMock(return_value=fresh)
    conv_objects.update = fake_update
    return history, conv_objects, fake_update


def _user_message(content: str) -> MagicMock:
    """Build a HumanMessage-shaped double with *content*."""
    msg = MagicMock()
    msg.__class__.__name__ = "HumanMessage"
    msg.content = content
    msg.additional_kwargs = {}
    return msg


def test_persist_message_dict_sets_first_user_message() -> None:
    """Appending the first user message persists the stored column."""
    history, conv_objects, fake_update = _mocked_history(7, None)

    with patch(
        "airunner_services.llm.managers.database_chat_message_history"
        "._message_build.Conversation",
        MagicMock(objects=conv_objects),
    ):
        history.add_message(_user_message("first hello"))

    # Two writes: the appended value, then the stored column.
    assert fake_update.call_count == 2
    persisted = fake_update.call_args_list[0].kwargs["value"][0]
    assert persisted["role"] == "user"
    assert persisted["content"] == "first hello"
    first_kwargs = fake_update.call_args_list[1].kwargs
    assert first_kwargs["first_user_message"] == "first hello"


def test_persist_message_dict_keeps_existing_first_user_message() -> None:
    """Later user messages must not overwrite the stored first message."""
    history, conv_objects, fake_update = _mocked_history(
        8, "original first"
    )

    with patch(
        "airunner_services.llm.managers.database_chat_message_history"
        "._message_build.Conversation",
        MagicMock(objects=conv_objects),
    ):
        history.add_message(_user_message("second message"))

    # Only the appended value is written; the stored column is
    # left alone once set.
    assert fake_update.call_count == 1
    update_kwargs = fake_update.call_args.kwargs
    assert update_kwargs["value"][0]["content"] == "second message"
    assert "first_user_message" not in update_kwargs, (
        "first_user_message must not be overwritten once set"
    )
