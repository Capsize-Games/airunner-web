"""Recovery-key API and cryptographic preservation tests."""

from __future__ import annotations

import datetime
import hashlib
import os
import uuid

import pytest
from airunner_engine.database.db.engine import create_configured_engine
from airunner_engine.database.session import public_session_scope, reset_engine
from airunner_engine.database.setup_database import setup_database
from airunner_engine.utils.crypto.user_envelope import (
    decode_salt,
    derive_kek,
    unwrap_dek,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from extensions.auth.server.limiter import limiter
from extensions.auth.server.models import Account
from extensions.auth.server.password_reset_token import PasswordResetToken
from extensions.auth.server.recovery_key_crypto import (
    unwrap_dek_for_recovery,
)
from extensions.auth.server.routes import router as auth_router


def _app() -> FastAPI:
    from extensions.auth.server.middleware import register

    limiter.enabled = False
    app = FastAPI()
    register(app)
    app.include_router(auth_router, prefix="/api/v1/auth")
    return app


@pytest.fixture()
def _recovery_test_db(monkeypatch: pytest.MonkeyPatch) -> str:
    """Require the dedicated recovery database before setup mutates it."""
    url = os.environ.get("AIRUNNER_TEST_DATABASE_URL")
    assert url, "AIRUNNER_TEST_DATABASE_URL must be explicitly configured"
    app_url = os.environ.get("AIRUNNER_DATABASE_URL")
    monkeypatch.setenv("DATABASE_URL", url)
    monkeypatch.setenv("AIRUNNER_DATABASE_URL", url)
    reset_engine()
    _assert_test_database(url, app_url)
    setup_database(url)
    reset_engine()
    return url


def _assert_test_database(url: str, app_url: str | None) -> None:
    """Verify the live driver connection before any test DB setup.

    Fail closed unless the target is a disposable test database: it
    must not be the application's database, and its name must say
    so. (This used to demand one specific dev-machine database
    name, which CI never provides.)
    """
    from sqlalchemy.engine import make_url

    engine = create_configured_engine(url)
    try:
        with engine.connect() as connection:
            dbname = connection.connection.driver_connection.info.dbname
            app_dbname = make_url(app_url).database if app_url else None
            assert dbname != app_dbname, (
                "refusing to run destructive recovery tests against "
                f"the application database {dbname!r}"
            )
            assert "test" in dbname, (
                f"refusing: database {dbname!r} does not look disposable"
            )
    finally:
        engine.dispose()


@pytest.fixture()
def _registered(_recovery_test_db: str) -> dict:
    reset_engine()
    client = TestClient(_app())
    email = f"recovery-{uuid.uuid4().hex}@example.invalid"
    password = "BlueSky!Recovery-Password-4829"
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    assert response.status_code == 201
    result = response.json()
    return {
        "client": client,
        "email": email,
        "password": SecretStr(password),
        "access_token": SecretStr(result["access_token"]),
    }


def _auth_headers(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}


def _account_by_email(email: str) -> dict:
    with public_session_scope() as session:
        account = session.query(Account).filter(Account.email == email).one()
        return _account_snapshot(account)


def _account_snapshot(account: Account) -> dict:
    return {
        "id": account.id,
        "wrapped_dek": account.wrapped_dek,
        "dek_kdf_salt": account.dek_kdf_salt,
        "dek_kdf_params": account.dek_kdf_params,
        "recovery_wrapped_dek": account.recovery_wrapped_dek,
        "recovery_key_created_at": account.recovery_key_created_at,
    }


def test_creation_requires_password_and_persists_only_wrapper(
    _registered: dict,
) -> None:
    """A bearer token alone cannot create or retrieve the recovery key."""
    client = _registered["client"]
    headers = _auth_headers(_registered["access_token"].get_secret_value())
    denied = client.post("/api/v1/auth/recovery-key", headers=headers,
                         json={"current_password": "wrong"})
    assert denied.status_code == 400
    created = client.post(
        "/api/v1/auth/recovery-key",
        headers=headers,
        json={"current_password": _password(_registered)},
    )
    assert created.status_code == 201
    key = created.json()["recovery_key"]
    assert created.headers["cache-control"] == "no-store"
    account = _account_by_email(_registered["email"])
    assert account["recovery_wrapped_dek"]
    assert key not in account["recovery_wrapped_dek"]


def test_recovery_preserves_dek_rotates_key_and_revokes_old_session(
    _registered: dict,
) -> None:
    """Recovery rewraps the original DEK and replaces prior credentials."""
    client = _registered["client"]
    headers = _auth_headers(_registered["access_token"].get_secret_value())
    old_key = _create_key(client, headers, _registered)
    account = _account_by_email(_registered["email"])
    old_dek = _password_dek(account, _password(_registered))
    recovered = client.post("/api/v1/auth/password-reset/recovery", json={
        "email": _registered["email"], "recovery_key": old_key,
        "new_password": "GreenForest!New-Password-9712",
    })
    assert recovered.status_code == 200
    _assert_recovery_preserved(
        _registered["email"], recovered.json(), old_dek
    )
    old_session = client.get("/api/v1/auth/me", headers=headers)
    assert old_session.status_code == 401


def _create_key(client, headers: dict, data: dict) -> str:
    response = client.post(
        "/api/v1/auth/recovery-key", headers=headers,
        json={"current_password": _password(data)},
    )
    assert response.status_code == 201
    return response.json()["recovery_key"]


def test_login_accepts_email_and_exact_username(_registered: dict) -> None:
    """Both established account identifiers authenticate the owner."""
    account = _account_by_email(_registered["email"])
    with public_session_scope() as session:
        username = session.query(Account).filter_by(
            id=account["id"]
        ).one().username
    client = _registered["client"]
    password = _password(_registered)
    for identifier in (_registered["email"], username):
        response = client.post("/api/v1/auth/login", json={
            "email": identifier, "password": password,
        })
        assert response.status_code == 200
        assert response.json()["access_token"]


def _password_dek(account: dict, password: str) -> bytes:
    """Unwrap an account DEK for cryptographic equality assertions."""
    kek = derive_kek(password, decode_salt(account["dek_kdf_salt"]),
                     account["dek_kdf_params"])
    return unwrap_dek(account["wrapped_dek"], kek)


def _password(data: dict) -> str:
    return data["password"].get_secret_value()


def _assert_recovery_preserved(
    email: str, data: dict, expected_dek: bytes
) -> None:
    """Check that replacement key and new password preserve one DEK."""
    assert data["access_token"] and data["refresh_token"]
    assert data["recovery_key"].startswith("uwu-rk1.")
    account = _account_by_email(email)
    dek = _password_dek(account, "GreenForest!New-Password-9712")
    assert dek == expected_dek
    assert unwrap_dek_for_recovery(
        account["recovery_wrapped_dek"], data["recovery_key"]
    ) == expected_dek


def test_email_reset_requires_ack_and_clears_old_recovery_key(
    _registered: dict,
) -> None:
    """Destructive email reset is explicit and invalidates stale keys."""
    account = _account_by_email(_registered["email"])
    token = f"synthetic-reset-{uuid.uuid4().hex}"
    _create_key(
        _registered["client"],
        _auth_headers(_registered["access_token"].get_secret_value()),
        _registered,
    )
    _insert_reset_token(account["id"], token)
    denied = _confirm_email_reset(_registered, token, False)
    assert denied.status_code == 409
    assert not _reset_token_used(token)
    accepted = _confirm_email_reset(_registered, token, True)
    assert accepted.status_code == 200
    account = _account_by_email(_registered["email"])
    assert account["recovery_wrapped_dek"] is None
    assert account["recovery_key_created_at"] is None


def _insert_reset_token(account_id: int, token: str) -> None:
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    with public_session_scope() as session:
        session.add(PasswordResetToken(
            account_id=account_id, token_hash=token_hash,
            expires_at=datetime.datetime.now(datetime.timezone.utc)
            + datetime.timedelta(hours=1), used=False,
        ))


def _confirm_email_reset(data: dict, token: str, acknowledged: bool):
    """Submit the existing reset link with an explicit loss decision."""
    return data["client"].post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": token, "new_password": "PurpleRiver!Reset-3497",
              "acknowledgement_history_loss": acknowledged},
    )


def _reset_token_used(token: str) -> bool:
    """Return the one-time-token state without exposing account data."""
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    with public_session_scope() as session:
        row = session.query(PasswordResetToken).filter_by(
            token_hash=token_hash
        ).one()
        return row.used


def test_password_reset_recovery_is_rate_limited() -> None:
    """POST /password-reset/recovery enforces 5 attempts/hour/IP.

    Happy: five attempts reach the endpoint (rejected on the bogus
    credentials, never on rate). Sad: the sixth attempt is rejected
    with 429 before any credential work happens. Bad: the 429 body
    carries no account data.
    """
    from extensions.auth.server.middleware import register
    from extensions.auth.server.routes import router as auth_router

    previous = limiter.enabled
    limiter.enabled = True
    try:
        app = FastAPI()
        register(app)
        app.include_router(auth_router, prefix="/api/v1/auth")
        # Record 500s instead of raising: the bogus credentials
        # legitimately fail inside the endpoint (no test database
        # here) — what matters is the limiter runs before that.
        client = TestClient(app, raise_server_exceptions=False)
        body = {
            "email": "nobody@example.invalid",
            "recovery_key": "WRONG RECOVERY KEY",
            "new_password": "BlueSky!Recovery-Password-4829",
        }
        responses = [
            client.post("/api/v1/auth/password-reset/recovery",
                        json=body)
            for _ in range(6)
        ]
    finally:
        limiter.enabled = previous
    statuses = [response.status_code for response in responses]
    assert all(status != 429 for status in statuses[:5]), statuses
    assert statuses[5] == 429, statuses
    assert responses[5].json().get("email") is None
