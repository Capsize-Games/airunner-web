"""RETURNING / FOR UPDATE dialect proofs for S1a census sites.

Census (``database/db/dialect_types.py``): 1 ``pg_insert`` upsert
(``projects/uwuchat/server/email/contacts.py``) plus 2
``.returning(`` sites (the contacts upsert and
``code_credits_service.py``'s ``update().returning()``), and 8
``with_for_update()`` sites. The real production functions are
executed here against SQLite engines from
``create_configured_engine`` — the factory every runtime session
uses — with only their session-scope binding redirected.
PostgreSQL rendering is asserted at compile level and by the
existing live-Postgres tests for these paths.

Proven divergence: SQLite renders no ``FOR UPDATE``; the
single-writer WAL file serializes instead. Re-arguing each of
the 8 sites' races under that model is S1c/S1e review work,
not something a statement-level test can settle.
"""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from extensions.auth.server.models import Account
from projects.uwuchat.server import code_credits_service as credits
from projects.uwuchat.server.email import contacts
from projects.uwuchat.server.models.code_credit_transaction import (
    CodeCreditTransaction,
)
from sqlalchemy.dialects import postgresql, sqlite
from sqlite_substrate_helpers import engine_with as _engine_with
from sqlite_substrate_helpers import make_account as _make_account
from sqlite_substrate_helpers import session_scope_on as _scope

from airunner_engine.database.models.email_contact import EmailContact


def _message(sender: str, name: str, recipient: str) -> SimpleNamespace:
    """Build one provider-level message stub for contacts."""
    return SimpleNamespace(
        from_address=sender,
        from_name=name,
        to_addresses=[{"address": recipient, "name": "Bob"}],
        cc_addresses=[],
    )


class TestContactsUpsertReturning:
    """The pg_insert ON CONFLICT ... RETURNING site, on SQLite."""

    def test_bulk_upsert_increments_and_returns_ids(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Real _upsert_contacts inserts, then increments in place."""
        with _engine_with(EmailContact) as engine:
            monkeypatch.setattr(
                contacts, "session_scope", lambda: _scope(engine)
            )
            first = contacts._upsert_contacts(1, self._batch(2))
            second = contacts._upsert_contacts(1, self._batch(1))
            self._assert_counts(engine, first, second)

    @staticmethod
    def _batch(count: int) -> list[SimpleNamespace]:
        """Build *count* identical alice->bob messages."""
        return [
            _message("alice@x.io", "Alice", "bob@x.io")
            for _ in range(count)
        ]

    @staticmethod
    def _assert_counts(
        engine: sa.Engine, first: list, second: list
    ) -> None:
        """Assert stable ids and 2+1 accumulated header counts."""
        assert {r[0] for r in first} == {"alice@x.io", "bob@x.io"}
        assert {r[2] for r in first} == {r[2] for r in second}
        with _scope(engine) as session:
            rows = {
                c.email_address: (
                    c.message_count_from,
                    c.message_count_to,
                    c.display_name,
                )
                for c in session.query(EmailContact).all()
            }
        assert rows["alice@x.io"] == (3, 0, "Alice")
        assert rows["bob@x.io"] == (0, 3, "Bob")


class TestCodeCreditsUpdateReturning:
    """The update().returning() site plus its public-schema ledger."""

    def test_topup_and_idempotent_debit_on_sqlite(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Real credits service runs end-to-end on SQLite."""
        with _engine_with(Account, CodeCreditTransaction) as engine:
            monkeypatch.setattr(
                credits,
                "public_session_scope",
                lambda: _scope(engine),
            )
            monkeypatch.setattr(
                credits, "plane_emit", lambda *a, **k: None
            )
            with _scope(engine) as session:
                account_id = _make_account(session)
            self._exercise_credits(account_id)

    @staticmethod
    def _exercise_credits(account_id: int) -> None:
        """Top up 5, debit 1.25 twice; balance moves only once."""
        assert credits.add_credits(
            account_id, Decimal(5), note="seed"
        ) == Decimal(5)
        debit = credits.debit_session_usage(
            account_id, "sess-1", Decimal("1.25")
        )
        assert debit == Decimal("3.75")
        again = credits.debit_session_usage(
            account_id, "sess-1", Decimal("1.25")
        )
        assert again == Decimal("3.75")
        assert credits.get_balance(account_id) == Decimal("3.75")


class TestWithForUpdate:
    """with_for_update(): locked on PG, plain select on SQLite."""

    def test_executes_on_sqlite_and_still_locks_on_pg(self) -> None:
        """SQLite returns/mutates the row; PG SQL keeps FOR UPDATE."""
        with _engine_with(Account) as engine:
            with _scope(engine) as session:
                account_id = _make_account(session)
            pg_sql, lite_sql = self._lock_and_bump(engine, account_id)
            with _scope(engine) as session:
                row = session.get(Account, account_id)
                assert row is not None and row.token_version == 7
        assert "FOR UPDATE" in pg_sql
        assert "FOR UPDATE" not in lite_sql

    @staticmethod
    def _lock_and_bump(
        engine: sa.Engine, account_id: int
    ) -> tuple[str, str]:
        """Run the locked select on SQLite; return both SQL forms."""
        with _scope(engine) as session:
            query = (
                session.query(Account)
                .filter_by(id=account_id)
                .with_for_update()
            )
            pg_sql = str(
                query.statement.compile(dialect=postgresql.dialect())
            )
            lite_sql = str(
                query.statement.compile(dialect=sqlite.dialect())
            )
            row = query.first()
            assert row is not None
            row.token_version = 7
        return pg_sql, lite_sql
