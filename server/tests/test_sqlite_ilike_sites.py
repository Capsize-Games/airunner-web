"""ILIKE dialect proofs for the 8 S1a census sites (S1c-2).

Sites by model: ``KnowledgeTag.name`` (knowledge_search x2),
``CalendarEvent.title`` (calendar tools x3) and
``CalendarEvent.recurrence_days`` (productivity snapshot x1),
``Conversation.title``/``user_name`` (conversation inspector
x2). SQLAlchemy renders ``ilike`` on SQLite as
``lower(col) LIKE lower(?)``; these tests execute each shape
against a real SQLite engine from ``create_configured_engine``.

Proven divergence: SQLite ``lower()`` folds ASCII only, so
case-folding here is ASCII-exact where Postgres ``ILIKE``
folds more of Unicode. The census columns hold ASCII search
terms (tags, titles, weekday abbreviations); a non-ASCII
parity requirement would need its own slice.
"""

from __future__ import annotations

import datetime

import sqlalchemy as sa
from cryptography.fernet import Fernet
from projects.uwuchat.server.models.calendar_event import CalendarEvent
from sqlite_substrate_helpers import engine_with as _engine_with
from sqlite_substrate_helpers import session_scope_on as _scope

from airunner_engine.database.models.chatbot import Chatbot
from airunner_engine.database.models.conversation import Conversation
from airunner_engine.database.models.knowledge_tag import KnowledgeTag
from airunner_engine.database.models.user import User
from airunner_engine.utils.crypto.dek_cache import dek_scope


class TestKnowledgeTagIlike:
    """knowledge_search.py:183,241 — tag name lookup."""

    def test_tag_name_folds_case_on_sqlite(self) -> None:
        """Lower/upper patterns both match the stored tag name."""
        with _engine_with(KnowledgeTag) as engine, _scope(engine) as s:
            s.add_all(
                [
                    KnowledgeTag(name="AstroPhysics", chatbot_id=1),
                    KnowledgeTag(name="Geology", chatbot_id=1),
                ]
            )
            s.flush()
            assert self._names(s, "%astrophysics%") == ["AstroPhysics"]
            assert self._names(s, "%GEO%") == ["Geology"]
            assert self._names(s, "%botany%") == []

    @staticmethod
    def _names(session: sa.orm.Session, pattern: str) -> list[str]:
        """Return tag names matching one ilike pattern."""
        rows = (
            session.query(KnowledgeTag)
            .filter(KnowledgeTag.name.ilike(pattern))
            .all()
        )
        return [row.name for row in rows]


class TestCalendarIlike:
    """Calendar tools x3 (title) + snapshot x1 (recurrence_days)."""

    def test_title_and_recurrence_days_on_sqlite(self) -> None:
        """Title search and weekday-abbrev match fold case."""
        with _engine_with(User, Chatbot, CalendarEvent) as engine:
            with _scope(engine) as session:
                self._seed_event(session)
            with _scope(engine) as session:
                by_title = self._events(session, "title", "%dentist%")
                by_days = self._events(session, "days", "%wed%")
                misses = self._events(session, "title", "%vet%")
            assert by_title == ["Dentist Appointment"]
            assert by_days == ["Dentist Appointment"]
            assert misses == []

    @staticmethod
    def _seed_event(session: sa.orm.Session) -> None:
        """Insert one user and one recurring calendar event."""
        user = User(username="cal-tester")
        session.add(user)
        session.flush()
        session.add(
            CalendarEvent(
                user_id=user.id,
                title="Dentist Appointment",
                starts_at=datetime.datetime(2026, 1, 1, 9, 0),
                recurrence_days="Mon,Wed,Fri",
            )
        )

    @staticmethod
    def _events(
        session: sa.orm.Session, field: str, pattern: str
    ) -> list[str]:
        """Return event titles matching one ilike on *field*."""
        column = (
            CalendarEvent.title
            if field == "title"
            else CalendarEvent.recurrence_days
        )
        rows = (
            session.query(CalendarEvent)
            .filter(column.ilike(pattern))
            .all()
        )
        return [row.title for row in rows]


class TestInspectorIlike:
    """conversation_inspector routes.py:299-300 — title OR user."""

    def test_title_or_user_name_on_sqlite(self) -> None:
        """Inspector search matches either column, case-folded."""
        dek = Fernet.generate_key()
        models = (User, Chatbot, Conversation)
        with _engine_with(*models) as engine, dek_scope(dek):
            with _scope(engine) as session:
                session.add(self._conversation())
            with _scope(engine) as session:
                assert self._search(session, "%weekly%") == 1
                assert self._search(session, "%ALICE%") == 1
                assert self._search(session, "%zebra%") == 0

    @staticmethod
    def _conversation() -> Conversation:
        """Build one searchable conversation row."""
        return Conversation(
            value=[{"name": "User", "content": "hi"}],
            title="Weekly Sync Notes",
            chatbot_name="Sub",
            user_name="Alice",
        )

    @staticmethod
    def _search(session: sa.orm.Session, pattern: str) -> int:
        """Count inspector-style title/user_name ilike matches."""
        return (
            session.query(Conversation)
            .filter(
                sa.or_(
                    Conversation.title.ilike(pattern),
                    Conversation.user_name.ilike(pattern),
                )
            )
            .count()
        )
