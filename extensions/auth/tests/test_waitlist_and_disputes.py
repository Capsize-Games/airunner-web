"""Tests for waitlist service, registration gating, and repeat-offender ban.

Follows the pattern in test_promo_service.py (service-layer tests) and
test_routes.py (HTTP-level gating tests).
"""

from __future__ import annotations

import datetime
import hashlib
import secrets

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from airunner_engine.database.session import (
    public_session_scope,
    reset_engine,
)
from extensions.auth.server.models import Account
from extensions.auth.server.stripe_dispute import StripeDispute
from extensions.auth.server.waitlist_entry import WaitlistEntry
from extensions.auth.server.waitlist_service import (
    issue_invites,
    join_waitlist,
    redeem_invite_token,
)


def _app() -> FastAPI:
    from extensions.auth.server.limiter import limiter
    from extensions.auth.server.middleware import register as reg_mw
    from extensions.auth.server.routes import router as auth_router

    limiter.enabled = False
    app = FastAPI()
    reg_mw(app)
    app.include_router(auth_router, prefix="/api/v1/auth")
    return app


def _unique_email() -> str:
    import uuid
    return f"waitlist-{uuid.uuid4().hex[:12]}@example.com"


@pytest.fixture(autouse=True)
def _clean_waitlist(_db: str) -> None:
    """Empty the waitlist tables before each test in this file.

    The suite shares one database, so other tests' uninvited rows
    would otherwise leak into the order/count assertions below
    (issue_invites picks the oldest uninvited row table-wide)."""
    with public_session_scope() as session:
        session.query(WaitlistEntry).delete()
        session.query(StripeDispute).delete()


# ── waitlist_service: join_waitlist ──────────────────────────────


def test_join_waitlist_idempotent(_db: str) -> None:
    """Calling join_waitlist twice with the same email is a no-op."""
    reset_engine()
    email = _unique_email()
    join_waitlist(email, None)
    join_waitlist(email, None)
    with public_session_scope() as session:
        count = (
            session.query(WaitlistEntry)
            .filter(WaitlistEntry.email == email)
            .count()
        )
    assert count == 1


def test_join_waitlist_lowercases(_db: str) -> None:
    """Email is lowercased and stripped before storage."""
    reset_engine()
    email = "  MixedCase@Example.COM  "
    join_waitlist(email, None)
    with public_session_scope() as session:
        entry = (
            session.query(WaitlistEntry)
            .filter(WaitlistEntry.email == "mixedcase@example.com")
            .first()
        )
    assert entry is not None


# ── waitlist_service: issue_invites ──────────────────────────────


def test_issue_invites_assigns_tokens(_db: str) -> None:
    """issue_invites generates tokens for uninvited entries."""
    reset_engine()
    for _ in range(3):
        join_waitlist(_unique_email(), None)
    entries = issue_invites(2)
    assert len(entries) == 2
    for entry in entries:
        assert entry.token_hash is not None
        assert entry.token_expires_at is not None
        assert entry.invited_at is not None
        raw = getattr(entry, "_raw_token", None)
        assert raw is not None
        expected_hash = hashlib.sha256(raw.encode()).hexdigest()
        assert entry.token_hash == expected_hash


def test_issue_invites_respects_order(_db: str) -> None:
    """Oldest entries get invited first."""
    reset_engine()
    e1 = _unique_email()
    e2 = _unique_email()
    join_waitlist(e1, None)
    join_waitlist(e2, None)
    entries = issue_invites(1)
    assert len(entries) == 1
    assert entries[0].email == e1


def test_issue_invites_skips_already_invited(_db: str) -> None:
    """Already-invited entries are not re-invited."""
    reset_engine()
    join_waitlist(_unique_email(), None)
    issue_invites(1)
    # Second call with same count yields nothing.
    entries = issue_invites(1)
    assert len(entries) == 0


# ── waitlist_service: redeem_invite_token ────────────────────────


def test_redeem_valid_token(_db: str) -> None:
    """A valid, unexpired, unconsumed token is redeemable."""
    reset_engine()
    join_waitlist(_unique_email(), None)
    entries = issue_invites(1)
    raw = getattr(entries[0], "_raw_token", None)
    assert raw is not None
    result = redeem_invite_token(raw)
    assert result is not None
    assert result.id == entries[0].id


def test_redeem_invalid_token_returns_none(_db: str) -> None:
    """A garbage token returns None."""
    reset_engine()
    result = redeem_invite_token("not-a-real-token")
    assert result is None


def test_redeem_expired_token_returns_none(_db: str) -> None:
    """An expired token returns None."""
    reset_engine()
    join_waitlist(_unique_email(), None)
    entries = issue_invites(1)
    raw = getattr(entries[0], "_raw_token", None)
    assert raw is not None
    # Force expiry.
    with public_session_scope() as session:
        entry = session.get(WaitlistEntry, entries[0].id)
        entry.token_expires_at = datetime.datetime.now(
            datetime.timezone.utc,
        ) - datetime.timedelta(days=1)
        session.add(entry)
    result = redeem_invite_token(raw)
    assert result is None


def test_redeem_already_converted_returns_none(_db: str) -> None:
    """A token for an already-converted entry returns None."""
    reset_engine()
    join_waitlist(_unique_email(), None)
    entries = issue_invites(1)
    raw = getattr(entries[0], "_raw_token", None)
    assert raw is not None
    # Mark as converted against a real account: hardcoding id 1 only
    # worked when another test happened to have created it first.
    import uuid as _uuid

    with public_session_scope() as session:
        acct = Account(
            email=f"converted-{_uuid.uuid4().hex}@example.com",
            username=f"converted_{_uuid.uuid4().hex[:8]}",
            password_hash="unused",
            tenant_schema=f"tenant_{_uuid.uuid4().hex}",
        )
        session.add(acct)
        session.flush()
        entry = session.get(WaitlistEntry, entries[0].id)
        entry.converted_account_id = acct.id
        entry.converted_at = datetime.datetime.now(datetime.timezone.utc)
        session.add(entry)
    result = redeem_invite_token(raw)
    assert result is None


# ── Registration gating ──────────────────────────────────────────


def test_register_rejected_in_waitlist_mode(_db: str, monkeypatch) -> None:
    """Registration is rejected with detail_code when in waitlist mode
    and no token is provided."""
    reset_engine()
    monkeypatch.setenv("AIRUNNER_SIGNUP_MODE", "waitlist")
    monkeypatch.setenv("AIRUNNER_INVITE_CODE", "")
    client = TestClient(_app())
    email = _unique_email()
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "secure-password-123",
        },
    )
    assert response.status_code == 403
    detail = response.json().get("detail", {})
    assert detail.get("detail_code") == "waitlist_token_required"


def test_register_allowed_with_valid_waitlist_token(
    _db: str, monkeypatch,
) -> None:
    """Registration succeeds with a valid waitlist token in waitlist mode."""
    reset_engine()
    monkeypatch.setenv("AIRUNNER_SIGNUP_MODE", "waitlist")
    monkeypatch.setenv("AIRUNNER_INVITE_CODE", "")
    email = _unique_email()
    join_waitlist(email, None)
    entries = issue_invites(1)
    raw = getattr(entries[0], "_raw_token", None)
    assert raw is not None

    client = TestClient(_app())
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "secure-password-123",
            "waitlist_token": raw,
        },
    )
    assert response.status_code == 201
    data = response.json()
    assert "access_token" in data

    # Verify entry was marked converted.
    with public_session_scope() as session:
        entry = (
            session.query(WaitlistEntry)
            .filter(WaitlistEntry.email == email)
            .first()
        )
        assert entry is not None
        assert entry.converted_account_id is not None


def test_invite_required_returns_signup_mode(
    _db: str, monkeypatch,
) -> None:
    """GET /invite-required includes signup_mode."""
    reset_engine()
    monkeypatch.setenv("AIRUNNER_SIGNUP_MODE", "waitlist")
    client = TestClient(_app())
    response = client.get("/api/v1/auth/invite-required")
    assert response.status_code == 200
    data = response.json()
    assert data["required"] is False
    assert data["signup_mode"] == "waitlist"
    assert data["local_node"] is False


def test_invite_required_flags_local_node(
    _db: str, monkeypatch,
) -> None:
    """Offline posture reports local_node on the signup check."""
    reset_engine()
    monkeypatch.setenv("AIRUNNER_OFFLINE_MODE", "1")
    client = TestClient(_app())
    response = client.get("/api/v1/auth/invite-required")
    assert response.status_code == 200
    assert response.json()["local_node"] is True


# ── Repeat-offender ban ──────────────────────────────────────────


def test_second_dispute_sets_is_banned(_db: str, monkeypatch) -> None:
    """A second dispute on the same account sets is_banned=True."""
    reset_engine()
    monkeypatch.setenv("STRIPE_API_KEY", "sk_test_fake")
    # Create an account directly.
    email = _unique_email()
    import uuid
    tenant = f"tenant_{uuid.uuid4().hex}"
    with public_session_scope() as session:
        acct = Account(
            email=email,
            username=f"user_{uuid.uuid4().hex[:8]}",
            password_hash="unused",
            tenant_schema=tenant,
            stripe_customer_id="cus_fake",
        )
        session.add(acct)
        session.flush()
        account_id = acct.id

    from extensions.auth.server.stripe_routes_webhook import (
        _handle_dispute_created,
    )

    # Mock stripe.Charge.retrieve so the dispute handler can resolve
    # customer_id from the charge.
    import stripe as _stripe_module

    def _mock_retrieve(charge_id: str) -> dict:
        return {"customer": "cus_fake"}

    monkeypatch.setattr(
        _stripe_module.Charge, "retrieve", _mock_retrieve,
    )

    # Simulate first dispute.
    dispute_1 = {
        "id": "dp_fake_1",
        "charge": "ch_fake_1",
        "amount": 1000,
        "reason": "fraudulent",
        "status": "needs_response",
        "evidence_details": {},
    }
    _handle_dispute_created(dispute_1)

    with public_session_scope() as session:
        acct = session.get(Account, account_id)
        assert acct.is_suspended is True
        assert not acct.is_banned

    # Simulate second dispute.
    dispute_2 = {
        "id": "dp_fake_2",
        "charge": "ch_fake_2",
        "amount": 2000,
        "reason": "product_not_received",
        "status": "needs_response",
        "evidence_details": {},
    }
    _handle_dispute_created(dispute_2)

    with public_session_scope() as session:
        acct = session.get(Account, account_id)
        assert acct.is_banned is True
        assert acct.ban_reason == "repeat_chargeback"


def test_middleware_blocks_banned_account(_db: str, monkeypatch) -> None:
    """A banned account receives 403 on protected routes."""
    reset_engine()
    monkeypatch.setenv("AIRUNNER_SIGNUP_MODE", "open")
    monkeypatch.setenv("AIRUNNER_INVITE_CODE", "")
    client = TestClient(_app())
    email = _unique_email()
    password = "secure-password-123"

    # Register.
    resp = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 201
    token = resp.json()["access_token"]

    # Ban the account.
    with public_session_scope() as session:
        acct = (
            session.query(Account)
            .filter(Account.email == email)
            .first()
        )
        acct.is_banned = True
        acct.ban_reason = "test_ban"
        session.add(acct)

    # Request should be rejected.
    resp = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 403
    assert "banned" in resp.json().get("error", "").lower()
