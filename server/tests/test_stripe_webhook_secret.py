"""Unit tests for Stripe webhook secret validation (Part 1, round 5).

Tests that an empty or unset STRIPE_WEBHOOK_SECRET is rejected before
``construct_event`` can interpret it as a forgeable empty-key HMAC,
and that a properly-configured webhook with a real secret still works.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from extensions.auth.server.stripe_routes_webhook import stripe_webhook


def _build_signature(payload: bytes, secret: str) -> str:
    """Build a valid Stripe `Stripe-Signature` header value.

    Format: t=<unix_timestamp>,v1=<hex-encoded HMAC-SHA256>
    Per https://docs.stripe.com/webhooks#verify-manually
    """
    timestamp = int(time.time())
    signed_payload = f"{timestamp}.{payload.decode('utf-8')}".encode()
    computed = hmac.new(
        secret.encode("utf-8") if secret else b"",
        signed_payload,
        hashlib.sha256,
    ).hexdigest()
    return f"t={timestamp},v1={computed}"


def _make_request(body: dict, sig_header: str) -> MagicMock:
    """Build a mock FastAPI Request carrying a JSON body and a header."""
    payload = json.dumps(body).encode("utf-8")
    req = MagicMock()
    req.headers = {"stripe-signature": sig_header}

    async def _body() -> bytes:
        return payload

    req.body = _body
    return req


# ── Test helpers ──────────────────────────────────────────────────────


_REAL_SECRET = "whsec_test_secret_abc123"


# ── Tests ─────────────────────────────────────────────────────────────


class TestStripeWebhookEmptySecret:
    """Empty/unset STRIPE_WEBHOOK_SECRET must be rejected."""

    @patch.dict(
        os.environ, {"STRIPE_WEBHOOK_SECRET": ""}, clear=True
    )
    async def test_empty_secret_rejected(self):
        """A webhook with an empty signing secret must 500 immediately."""
        body = {
            "id": "evt_test_123",
            "type": "checkout.session.completed",
            "data": {
                "object": {
                    "id": "cs_test_456",
                    "metadata": {"account_id": "1"},
                },
            },
        }
        sig = _build_signature(
            json.dumps(body).encode("utf-8"), ""
        )
        req = _make_request(body, sig)
        with pytest.raises(HTTPException) as exc_info:
            await stripe_webhook(req)
        assert exc_info.value.status_code == 500
        assert "misconfiguration" in exc_info.value.detail.lower()

    @patch.dict(
        os.environ,
        {"STRIPE_WEBHOOK_SECRET": ""},
        clear=True,
    )
    async def test_empty_secret_rejected_regardless_of_sig(self):
        """Even with any clever signature, empty secret → 500."""
        body = {"id": "evt_any", "type": "ignored", "data": {}}
        sig = "t=9999999999,v1=abcdef1234567890"
        req = _make_request(body, sig)
        with pytest.raises(HTTPException) as exc_info:
            await stripe_webhook(req)
        assert exc_info.value.status_code == 500

    @patch.dict(
        os.environ,
        {"STRIPE_WEBHOOK_SECRET": _REAL_SECRET},
        clear=True,
    )
    @patch(
        "extensions.auth.server.stripe_routes_webhook.stripe.Webhook"
        ".construct_event"
    )
    @patch(
        "extensions.auth.server.stripe_routes_webhook.mark_processed"
    )
    @patch("extensions.auth.server.stripe_routes_webhook.claim_event")
    async def test_real_secret_passes_through(
        self, mock_claim, mock_mark_processed, mock_construct
    ):
        """With a real secret, construct_event is called normally.

        This does NOT test Stripe's own signature validation (that is
        their library's responsibility) — it only confirms our guard
        doesn't interfere with the legitimate path when the secret is
        set.
        """
        mock_construct.return_value = {
            "id": "evt_test_ok",
            "type": "checkout.session.completed",
            "data": {"object": {"metadata": {"account_id": "1"}}},
        }
        # Simulate a first delivery: the claim succeeds.
        mock_claim.return_value = True

        body = {"id": "evt_test_ok"}
        sig = _build_signature(
            json.dumps(body).encode("utf-8"), _REAL_SECRET
        )
        req = _make_request(body, sig)

        # Patch _dispatch_event so we don't actually process the event
        # in a unit-test environment with no DB.
        with patch(
            "extensions.auth.server.stripe_routes_webhook._dispatch_event"
        ) as mock_dispatch:
            result = await stripe_webhook(req)
            assert result == {"status": "ok"}
            mock_dispatch.assert_called_once()
            mock_mark_processed.assert_called_once_with("evt_test_ok")


class TestStripeInitStartupCheck:
    """_init_stripe logs CRITICAL when webhook secret is missing."""

    @patch.dict(
        os.environ,
        {
            "STRIPE_API_KEY": "sk_test_fake",
            "STRIPE_WEBHOOK_SECRET": "",
        },
        clear=True,
    )
    @patch("logging.getLogger")
    async def test_logs_critical_when_api_key_set_but_webhook_empty(
        self, mock_get_logger
    ):
        """CRITICAL log emitted when Stripe is configured but secret
        is unset."""
        from extensions.auth.server.stripe_routes import (
            _init_stripe,
        )

        mock_logger = mock_get_logger.return_value
        _init_stripe()
        mock_logger.critical.assert_called_once()
        call_arg = mock_logger.critical.call_args[0][0]
        assert "STRIPE_WEBHOOK_SECRET" in call_arg

    @patch.dict(
        os.environ,
        {
            "STRIPE_API_KEY": "sk_test_fake",
            "STRIPE_WEBHOOK_SECRET": _REAL_SECRET,
        },
        clear=True,
    )
    @patch("logging.getLogger")
    async def test_no_critical_when_secret_is_set(
        self, mock_get_logger
    ):
        """No CRITICAL log when webhook secret is properly configured."""
        from extensions.auth.server.stripe_routes import (
            _init_stripe,
        )

        mock_logger = mock_get_logger.return_value
        _init_stripe()
        mock_logger.critical.assert_not_called()
