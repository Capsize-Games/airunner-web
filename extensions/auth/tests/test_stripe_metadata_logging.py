"""Tests for Stripe metadata resolution logging in dispute handlers.

Verifies that the previously-silent ``except Exception: pass`` blocks
now log the failure for observability.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from airunner_engine.database.session import reset_engine


@pytest.fixture(autouse=True)
def _mock_stripe() -> None:
    """Mock Stripe SDK so tests don't hit real Stripe."""
    import stripe

    stripe.api_key = "sk_test_fake"
    stripe.Webhook = MagicMock()


# ---------------------------------------------------------------------------
# _handle_dispute_created — Charge retrieval failure is logged
# ---------------------------------------------------------------------------


def test_dispute_created_logs_charge_failure(
    _db: str, monkeypatch,
) -> None:
    """When Charge.retrieve raises, the exception is logged."""
    import uuid

    import stripe as _stripe

    from extensions.auth.server.stripe_routes_webhook import (
        _handle_dispute_created,
    )

    reset_engine()

    _stripe.Charge.retrieve = MagicMock(
        side_effect=Exception("Stripe API error"),
    )

    # _handle_dispute_created creates a function-scoped logger via
    # logging.getLogger(__name__).  Patch getLogger to capture calls.
    with patch("logging.getLogger") as mock_get_logger:
        mock_logger = MagicMock()
        mock_get_logger.return_value = mock_logger

        unique_id = f"dp_test_{uuid.uuid4().hex[:12]}"
        _handle_dispute_created({
            "id": unique_id,
            "charge": f"ch_{uuid.uuid4().hex[:12]}",
            "amount": 1000,
            "reason": "fraudulent",
            "status": "needs_response",
            "evidence_details": {},
        })

    # The handler calls logger.warning(...) on failure.
    assert mock_logger.warning.called, (
        "Logger must be called when Charge retrieval fails"
    )
    # Verify the warning message mentions the failure.
    warning_calls = [
        c for c in mock_logger.warning.call_args_list
        if "Failed to retrieve Charge" in str(c)
    ]
    assert warning_calls, (
        "Expected 'Failed to retrieve Charge' warning not found "
        "in logger calls"
    )
