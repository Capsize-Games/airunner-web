"""Functional tests for Stripe routes — webhook handler and verify-session.

All tests mock the Stripe SDK and real HTTP; no live Stripe calls.
"""

from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from airunner_engine.database.session import (
    public_session_scope,
    reset_engine,
)
from extensions.auth.server.models import Account
from extensions.auth.server.stripe_event import StripeEvent
from extensions.auth.server.stripe_routes import router as stripe_router
from airunner_engine.contract_enums import ModelService


def _app() -> FastAPI:
    """Build a minimal FastAPI app with the stripe router mounted."""
    app = FastAPI()
    app.include_router(stripe_router, prefix="/api/v1/auth/stripe")
    return app


def _webhook_body(event_id: str, event_type: str = "invoice.paid") -> dict:
    """Build a minimal Stripe event dict for testing."""
    return {
        "id": event_id,
        "type": event_type,
        "data": {"object": {"id": "sub_123"}},
    }


@pytest.fixture(autouse=True)
def _mock_stripe_verify(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mock Stripe signature verification so tests don't hit real
    Stripe. Also sets the webhook secret the route requires: without
    it the route fail-closes with 500 before signature verification,
    so the 400-path tests below could never reach their assertions."""
    from unittest.mock import MagicMock

    import stripe

    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test_only")
    stripe.Webhook = MagicMock()
    stripe.Webhook.construct_event = MagicMock()


# ---------------------------------------------------------------------------
# Signature rejection
# ---------------------------------------------------------------------------


def test_webhook_rejects_missing_signature(_db: str) -> None:
    """A webhook request with no Stripe-Signature header is rejected."""
    import stripe

    stripe.Webhook.construct_event.side_effect = ValueError(
        "No signature"
    )

    reset_engine()
    client = TestClient(_app())
    response = client.post(
        "/api/v1/auth/stripe/webhook",
        content=json.dumps(_webhook_body("evt_001")),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 400
    assert "Invalid webhook signature" in response.text


def test_webhook_rejects_invalid_signature(_db: str) -> None:
    """A webhook with a bad signature is rejected."""
    import stripe

    stripe.Webhook.construct_event.side_effect = ValueError(
        "Invalid signature"
    )

    reset_engine()
    client = TestClient(_app())
    response = client.post(
        "/api/v1/auth/stripe/webhook",
        content=json.dumps(_webhook_body("evt_001")),
        headers={
            "Content-Type": "application/json",
            "Stripe-Signature": "t=12345,v1=bad",
        },
    )
    assert response.status_code == 400
    assert "Invalid webhook signature" in response.text


# ---------------------------------------------------------------------------
# Idempotency — redelivered events don't double-process
# ---------------------------------------------------------------------------


def test_webhook_idempotent_on_replay(_db: str) -> None:
    """The same Stripe event ID processed twice returns 'already_processed'
    on the second delivery."""
    import stripe

    event_id = "evt_idem_001"

    # Clean up any leftover from previous test runs.
    with public_session_scope() as session:
        session.query(StripeEvent).filter(
            StripeEvent.stripe_event_id == event_id
        ).delete()
        session.flush()

    stripe.Webhook.construct_event.side_effect = None
    stripe.Webhook.construct_event.return_value = _webhook_body(
        event_id, "invoice.paid"
    )

    reset_engine()
    client = TestClient(_app())

    # First delivery — processes.
    r1 = client.post(
        "/api/v1/auth/stripe/webhook",
        content=json.dumps(_webhook_body(event_id)),
        headers={
            "Content-Type": "application/json",
            "Stripe-Signature": "t=1,v1=sig",
        },
    )
    assert r1.status_code == 200
    assert r1.json()["status"] == "ok"

    # Verify the event was logged.
    with public_session_scope() as session:
        row = (
            session.query(StripeEvent)
            .filter(StripeEvent.stripe_event_id == event_id)
            .first()
        )
        assert row is not None

    # Second delivery of the same event — already processed.
    r2 = client.post(
        "/api/v1/auth/stripe/webhook",
        content=json.dumps(_webhook_body(event_id)),
        headers={
            "Content-Type": "application/json",
            "Stripe-Signature": "t=1,v1=sig",
        },
    )
    assert r2.status_code == 200
    assert r2.json()["status"] == "already_processed"

    # Verify only one row exists.
    with public_session_scope() as session:
        count = (
            session.query(StripeEvent)
            .filter(StripeEvent.stripe_event_id == event_id)
            .count()
        )
        assert count == 1


# ---------------------------------------------------------------------------
# Unknown / malformed event types don't crash
# ---------------------------------------------------------------------------


def test_webhook_unknown_event_type_returns_200(_db: str) -> None:
    """An unrecognised event type returns 200 (not 500) to prevent Stripe
    retry storms."""
    import stripe

    event_id = "evt_unknown_type"

    # Clean up any leftover from previous test runs.
    with public_session_scope() as session:
        session.query(StripeEvent).filter(
            StripeEvent.stripe_event_id == event_id
        ).delete()
        session.flush()

    stripe.Webhook.construct_event.side_effect = None
    stripe.Webhook.construct_event.return_value = {
        "id": event_id,
        "type": "some.future.event.we.dont.handle",
        "data": {"object": {}},
    }

    reset_engine()
    client = TestClient(_app())
    response = client.post(
        "/api/v1/auth/stripe/webhook",
        content=json.dumps({"id": event_id}),
        headers={
            "Content-Type": "application/json",
            "Stripe-Signature": "t=1,v1=sig",
        },
    )
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


# ---------------------------------------------------------------------------
# verify-session — billing-bypass regression tests
# ---------------------------------------------------------------------------


@dataclass
class _TestAccount:
    """Lightweight value object to avoid DetachedInstanceError."""
    id: int
    tenant_schema: str


def _verify_app() -> FastAPI:
    """Build a minimal FastAPI app with auth middleware and stripe router."""
    from extensions.auth.server.limiter import limiter
    from extensions.auth.server.middleware import register as reg_mw

    limiter.enabled = False
    app = FastAPI()
    reg_mw(app)
    app.include_router(stripe_router, prefix="/api/v1/auth/stripe")
    return app


def _create_test_account(
    email: str = "",
    tier: str | None = None,
) -> _TestAccount:
    """Create a test Account row and return its ID and tenant."""
    if not email:
        email = f"stripe-{uuid.uuid4().hex[:8]}@example.com"

    with public_session_scope() as session:
        acct = Account(
            email=email,
            username=f"u_{uuid.uuid4().hex[:8]}",
            password_hash="unused_hash",
            tenant_schema=f"tenant_{uuid.uuid4().hex}",
            auth_provider=ModelService.LOCAL.value,
            stripe_subscription_tier=tier,
        )
        session.add(acct)
        session.flush()
        result = _TestAccount(
            id=int(acct.id),
            tenant_schema=str(acct.tenant_schema),
        )
    return result


def _auth_token(account: _TestAccount) -> str:
    """Return a Bearer token for *account*."""
    from extensions.auth.server.jwt import create_access_token

    return create_access_token(account.id, account.tenant_schema)


def test_verify_session_success(_db: str, monkeypatch) -> None:
    """A session whose account_id matches the caller applies the tier."""
    import stripe as _stripe

    reset_engine()
    monkeypatch.setenv("STRIPE_API_KEY", "sk_test_fake")
    acct = _create_test_account()
    token = _auth_token(acct)

    _stripe.checkout.Session.retrieve = lambda sid: {
        "payment_status": "paid",
        "metadata": {
            "account_id": str(acct.id),
            "tier": "companion",
        },
    }

    client = TestClient(_verify_app())
    response = client.post(
        "/api/v1/auth/stripe/verify-session",
        json={"session_id": "cs_test_123"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 200
    assert response.json()["tier"] == "companion"
    assert response.json()["status"] == "active"

    # Confirm the account row was mutated.
    with public_session_scope() as session:
        row = session.get(Account, acct.id)
        assert row.stripe_subscription_tier == "companion"
        assert row.stripe_subscription_status == "active"


def test_verify_session_wrong_account_rejected(
    _db: str, monkeypatch,
) -> None:
    """A session belonging to account B is rejected when called by
    account A (the billing-bypass vulnerability)."""
    import stripe as _stripe

    reset_engine()
    monkeypatch.setenv("STRIPE_API_KEY", "sk_test_fake")
    acct_a = _create_test_account()
    acct_b = _create_test_account()
    token_a = _auth_token(acct_a)

    _stripe.checkout.Session.retrieve = lambda sid: {
        "payment_status": "paid",
        "metadata": {
            "account_id": str(acct_b.id),
            "tier": "devoted",
        },
    }

    client = TestClient(_verify_app())
    response = client.post(
        "/api/v1/auth/stripe/verify-session",
        json={"session_id": "cs_test_456"},
        headers={"Authorization": f"Bearer {token_a}"},
    )
    assert response.status_code == 403
    assert "does not belong" in response.json()["detail"].lower()

    # Assert account A's tier was NOT mutated.
    with public_session_scope() as session:
        row = session.get(Account, acct_a.id)
        assert row.stripe_subscription_tier is None


def test_verify_session_unpaid_rejected(_db: str, monkeypatch) -> None:
    """A session with payment_status != 'paid'/'no_payment_required'
    is rejected with 400."""
    import stripe as _stripe

    reset_engine()
    monkeypatch.setenv("STRIPE_API_KEY", "sk_test_fake")
    acct = _create_test_account()
    token = _auth_token(acct)

    _stripe.checkout.Session.retrieve = lambda sid: {
        "payment_status": "unpaid",
        "metadata": {
            "account_id": str(acct.id),
            "tier": "companion",
        },
    }

    client = TestClient(_verify_app())
    response = client.post(
        "/api/v1/auth/stripe/verify-session",
        json={"session_id": "cs_test_unpaid"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 400
    assert "payment not completed" in response.json()["detail"].lower()


def test_verify_session_no_tier_rejected(_db: str, monkeypatch) -> None:
    """A session with no tier in metadata is rejected with 400."""
    import stripe as _stripe

    reset_engine()
    monkeypatch.setenv("STRIPE_API_KEY", "sk_test_fake")
    acct = _create_test_account()
    token = _auth_token(acct)

    _stripe.checkout.Session.retrieve = lambda sid: {
        "payment_status": "paid",
        "metadata": {"account_id": str(acct.id)},
    }

    client = TestClient(_verify_app())
    response = client.post(
        "/api/v1/auth/stripe/verify-session",
        json={"session_id": "cs_test_no_tier"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 400
    assert "no tier" in response.json()["detail"].lower()


def test_verify_session_no_account_id_rejected(
    _db: str, monkeypatch,
) -> None:
    """A session with no account_id in metadata is rejected — the
    int(metadata.get('account_id', 0) or 0) fallback must not match
    any real account (including id 0)."""
    import stripe as _stripe

    reset_engine()
    monkeypatch.setenv("STRIPE_API_KEY", "sk_test_fake")
    acct = _create_test_account()
    token = _auth_token(acct)

    _stripe.checkout.Session.retrieve = lambda sid: {
        "payment_status": "paid",
        "metadata": {"tier": "companion"},
    }

    client = TestClient(_verify_app())
    response = client.post(
        "/api/v1/auth/stripe/verify-session",
        json={"session_id": "cs_test_no_acct"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403
    assert "does not belong" in response.json()["detail"].lower()


def test_verify_session_unauthenticated_rejected(
    _db: str, monkeypatch,
) -> None:
    """A caller with no auth token receives 401."""
    reset_engine()
    monkeypatch.setenv("STRIPE_API_KEY", "sk_test_fake")
    client = TestClient(_verify_app())
    response = client.post(
        "/api/v1/auth/stripe/verify-session",
        json={"session_id": "cs_test_noauth"},
    )
    assert response.status_code == 401
