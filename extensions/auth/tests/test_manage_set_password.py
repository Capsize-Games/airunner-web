"""Operator password reset for accounts without email delivery."""

from __future__ import annotations

import os
import uuid

import pytest
from airunner_engine.database.session import reset_engine
from airunner_engine.database.setup_database import setup_database
from sqlalchemy.exc import SQLAlchemyError

from extensions.auth.server.manage import (
    build_parser,
    cmd_set_password,
    set_account_password,
)
from extensions.auth.server.models import Account
from extensions.auth.server.passwords import verify_password
from extensions.auth.server.routes import (
    AccountValidationError,
    create_account,
)
from extensions.auth.server.storage import public_session

OLD_PASSWORD = "correct-horse-battery-staple-old-42"
NEW_PASSWORD = "correct-horse-battery-staple-new-42"


@pytest.fixture()
def _isolated_db(monkeypatch: pytest.MonkeyPatch) -> str:
    """Point the suite at an isolated test database, never owner data."""
    db_url = os.environ.get("AIRUNNER_TEST_DATABASE_URL", "")
    if not db_url.startswith("postgres"):
        pytest.skip("AIRUNNER_TEST_DATABASE_URL is not configured")
    from sqlalchemy.engine import make_url

    name = (make_url(db_url).database or "").lower()
    if name == "airunner" or "test" not in name:
        pytest.fail(f"refusing to run fixtures against database {name!r}")
    monkeypatch.setenv("AIRUNNER_DATABASE_URL", db_url)
    monkeypatch.setenv("AIRUNNER_DISABLE_DB_SETUP_CACHE", "1")
    reset_engine()
    try:
        setup_database()
    except (OSError, SQLAlchemyError) as exc:
        pytest.skip(f"Database unavailable: {exc}")
    return db_url


@pytest.fixture()
def _account(_isolated_db: str) -> dict:
    """Create one account row (no tenant) and remove it afterwards."""
    email = f"setpw-{uuid.uuid4().hex[:12]}@example.test"
    account_id, _ = create_account(
        email, OLD_PASSWORD, provision_tenant=False
    )
    yield {"id": account_id, "email": email}
    with public_session() as session:
        row = session.query(Account).filter(
            Account.id == account_id
        ).first()
        if row is not None:
            session.delete(row)


def _fetch(email: str) -> Account:
    with public_session() as session:
        account = session.query(Account).filter(
            Account.email == email
        ).first()
        assert account is not None
        session.expunge(account)
        return account


def test_reset_changes_password_and_rotates_envelope(_account: dict):
    email = _account["email"]
    before = _fetch(email)
    result = set_account_password(email, NEW_PASSWORD, True)
    assert result["dek_rotated"] is True
    after = _fetch(email)
    assert verify_password(NEW_PASSWORD, after.password_hash)
    assert not verify_password(OLD_PASSWORD, after.password_hash)
    assert after.token_version == (before.token_version or 0) + 1
    assert after.dek_version == (before.dek_version or 1) + 1
    assert after.wrapped_dek != before.wrapped_dek


def test_reset_requires_history_acknowledgement(_account: dict):
    email = _account["email"]
    with pytest.raises(AccountValidationError):
        set_account_password(email, NEW_PASSWORD, False)
    account = _fetch(email)
    assert verify_password(OLD_PASSWORD, account.password_hash)


def test_reset_rejects_unknown_email(_isolated_db: str):
    with pytest.raises(SystemExit):
        set_account_password("nobody@example.invalid", NEW_PASSWORD, True)


def test_reset_rejects_weak_password(_account: dict):
    with pytest.raises(AccountValidationError):
        set_account_password(_account["email"], "password123", True)


def test_cli_wiring_registers_set_password():
    args = build_parser().parse_args(
        ["set-password", "--email", "a@b.c"]
    )
    assert args.func is cmd_set_password
    assert args.acknowledge_history_loss is False
