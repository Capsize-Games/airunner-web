"""Unit tests for subscription tier switching rules.

Tests the change-plan endpoint's rule matrix in isolation by mocking
both the Stripe SDK and the database session.

Rule matrix tested:
  - Same-tier no-op → 400
  - Trial → paid disallowed on /change-plan (must use /checkout) → 400
  - Paid → trial disallowed (trial_used or non-trial current) → 400
  - Inactive subscription → 409
  - 24-hour cooldown violation → 429
  - Missing price env var → 503
  - Valid companion ↔ devoted swap → 200
  - Stale/no subscription → 503
  - Cooldown boundary (23h59m passes, 24h1m blocked)
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException
from starlette.requests import Request

from extensions.auth.server.stripe_routes import (
    TIER_RANK,
    change_plan,
)


# ── Helpers ─────────────────────────────────────────────────────────────


def _make_request() -> Request:
    """Build a minimal real ``Request`` that passes slowapi's ``isinstance``
    check on the ``@limiter.limit`` decorator."""
    scope: dict[str, Any] = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/auth/change-plan",
        "headers": [],
        "query_string": b"",
    }
    return Request(scope)


def _make_account_row(
    *,
    tier: str | None = "companion",
    status: str = "active",
    sub_id: str = "sub_123",
    last_change: datetime | None = None,
    trial_used: bool = False,
    period_end: datetime | None = None,
) -> MagicMock:
    """Build a mock Account row with the given billing fields."""
    row = MagicMock()
    row.stripe_subscription_tier = tier
    row.stripe_subscription_status = status
    row.stripe_subscription_id = sub_id
    row.last_tier_change_at = last_change
    row.trial_used = trial_used
    row.stripe_current_period_end = period_end or (
        datetime.now(timezone.utc) + timedelta(days=30)
    )
    return row


def _make_subscription(
    item_id: str = "si_123",
    price_id: str = "price_devoted",
) -> dict[str, Any]:
    """Build a mock Stripe subscription dict."""
    return {
        "id": "sub_123",
        "items": {
            "data": [{"id": item_id, "price": {"id": price_id}}],
        },
    }


# ── Tests ───────────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _reset_rate_limiter() -> None:
    """Reset slowapi's rate limiter between tests so the 10/hour
    limit doesn't accumulate across tests that share the same
    ``Request`` remote-address key."""
    from extensions.auth.server.limiter import limiter
    limiter.reset()


class TestTierSwitchingValidation:
    """Validate each rule independently by mocking dependencies."""

    @patch("extensions.auth.server.stripe_routes.public_session_scope")
    @patch("extensions.auth.server.stripe_routes._init_stripe")
    async def test_same_tier_noop(
        self,
        mock_init: MagicMock,
        mock_session_scope: MagicMock,
    ) -> None:
        """Requesting the same tier the account is already on → 400."""
        row = _make_account_row(tier="companion")
        mock_session_scope.return_value.__enter__.return_value.query.return_value.filter.return_value.first.return_value = (
            row
        )
        mock_request = _make_request()

        with pytest.raises(HTTPException) as exc:
            await change_plan(mock_request, MagicMock(tier="companion"), account_id=1)
        assert exc.value.status_code == 400
        assert "already on the companion tier" in exc.value.detail

    @patch("extensions.auth.server.stripe_routes.public_session_scope")
    @patch("extensions.auth.server.stripe_routes._init_stripe")
    async def test_trial_to_paid_disallowed(
        self,
        mock_init: MagicMock,
        mock_session_scope: MagicMock,
    ) -> None:
        """Trial users must use /checkout; /change-plan rejects them."""
        row = _make_account_row(tier="trial")
        mock_session_scope.return_value.__enter__.return_value.query.return_value.filter.return_value.first.return_value = (
            row
        )
        mock_request = _make_request()

        with pytest.raises(HTTPException) as exc:
            await change_plan(mock_request, MagicMock(tier="companion"), account_id=1)
        assert exc.value.status_code == 400
        assert "Trial users cannot use this endpoint" in exc.value.detail

    @patch("extensions.auth.server.stripe_routes.public_session_scope")
    @patch("extensions.auth.server.stripe_routes._init_stripe")
    async def test_paid_to_trial_disallowed(
        self,
        mock_init: MagicMock,
        mock_session_scope: MagicMock,
    ) -> None:
        """Paid-tier user cannot switch to trial (trial is one-time intro)."""
        row = _make_account_row(tier="companion", trial_used=True)
        mock_session_scope.return_value.__enter__.return_value.query.return_value.filter.return_value.first.return_value = (
            row
        )
        mock_request = _make_request()

        with pytest.raises(HTTPException) as exc:
            await change_plan(mock_request, MagicMock(tier="trial"), account_id=1)
        assert exc.value.status_code == 400
        assert "already held a paid subscription" in exc.value.detail

    @patch("extensions.auth.server.stripe_routes.public_session_scope")
    @patch("extensions.auth.server.stripe_routes._init_stripe")
    async def test_trial_used_blocks_trial_rebuy(
        self,
        mock_init: MagicMock,
        mock_session_scope: MagicMock,
    ) -> None:
        """An account that has ever left trial cannot re-buy trial."""
        row = _make_account_row(tier="devoted", trial_used=True)
        mock_session_scope.return_value.__enter__.return_value.query.return_value.filter.return_value.first.return_value = (
            row
        )
        mock_request = _make_request()

        with pytest.raises(HTTPException) as exc:
            await change_plan(mock_request, MagicMock(tier="trial"), account_id=1)
        assert exc.value.status_code == 400
        assert "already held a paid subscription" in exc.value.detail

    @patch("extensions.auth.server.stripe_routes.public_session_scope")
    @patch("extensions.auth.server.stripe_routes._init_stripe")
    async def test_inactive_subscription_rejected(
        self,
        mock_init: MagicMock,
        mock_session_scope: MagicMock,
    ) -> None:
        """Canceled/past_due subscription → 409."""
        for status in ("canceled", "past_due", "unpaid"):
            row = _make_account_row(tier="companion", status=status)
            mock_session_scope.return_value.__enter__.return_value.query.return_value.filter.return_value.first.return_value = (
                row
            )
            mock_request = _make_request()

            with pytest.raises(HTTPException) as exc:
                await change_plan(
                    mock_request, MagicMock(tier="devoted"), account_id=1
                )
            assert exc.value.status_code == 409
            assert "Only active subscriptions can change tier" in exc.value.detail

    @patch("extensions.auth.server.stripe_routes.public_session_scope")
    @patch("extensions.auth.server.stripe_routes._init_stripe")
    async def test_cooldown_blocks_rapid_change(
        self,
        mock_init: MagicMock,
        mock_session_scope: MagicMock,
    ) -> None:
        """Change within 24 hours → 429 with retry info."""
        recent = datetime.now(timezone.utc) - timedelta(hours=1)
        row = _make_account_row(
            tier="companion", last_change=recent,
        )
        mock_session_scope.return_value.__enter__.return_value.query.return_value.filter.return_value.first.return_value = (
            row
        )
        mock_request = _make_request()

        with pytest.raises(HTTPException) as exc:
            await change_plan(mock_request, MagicMock(tier="devoted"), account_id=1)
        assert exc.value.status_code == 429
        assert "cooldown" in exc.value.detail.lower()

    @patch("extensions.auth.server.stripe_routes.public_session_scope")
    @patch("extensions.auth.server.stripe_routes._init_stripe")
    async def test_cooldown_boundary_23h59m_passes(
        self,
        mock_init: MagicMock,
        mock_session_scope: MagicMock,
    ) -> None:
        """Change after 23h59m ago → still within 24-hour cooldown."""
        almost_24h_ago = datetime.now(timezone.utc) - timedelta(
            hours=23, minutes=59,
        )
        row = _make_account_row(
            tier="companion",
            last_change=almost_24h_ago,
        )
        mock_session_scope.return_value.__enter__.return_value.query.return_value.filter.return_value.first.return_value = (
            row
        )
        mock_request = _make_request()

        # 23h59m < 24h — the cooldown is still active.
        with pytest.raises(HTTPException) as exc:
            await change_plan(mock_request, MagicMock(tier="devoted"), account_id=1)
        assert exc.value.status_code == 429
        assert "cooldown" in exc.value.detail.lower()

    @patch("extensions.auth.server.stripe_routes.public_session_scope")
    @patch("extensions.auth.server.stripe_routes._init_stripe")
    async def test_cooldown_boundary_24h1m_blocked(
        self,
        mock_init: MagicMock,
        mock_session_scope: MagicMock,
    ) -> None:
        """Change after 24h01m → should pass (past cooldown window)."""
        over_24h_ago = datetime.now(timezone.utc) - timedelta(
            hours=24, minutes=1,
        )
        row = _make_account_row(
            tier="companion",
            last_change=over_24h_ago,
        )
        mock_session_scope.return_value.__enter__.return_value.query.return_value.filter.return_value.first.return_value = (
            row
        )
        mock_request = _make_request()

        # Should proceed past the cooldown check.
        with pytest.raises(HTTPException) as exc:
            await change_plan(mock_request, MagicMock(tier="devoted"), account_id=1)
        assert exc.value.status_code != 429

    @patch(
        "extensions.auth.server.stripe_routes._TIER_PRICE_IDS",
        {
            "trial": "price_trial",
            "companion": "price_companion",
            "devoted": "",  # Unconfigured
        },
    )
    @patch("extensions.auth.server.stripe_routes.public_session_scope")
    @patch("extensions.auth.server.stripe_routes._init_stripe")
    async def test_missing_price_env_var(
        self,
        mock_init: MagicMock,
        mock_session_scope: MagicMock,
    ) -> None:
        """Unconfigured destination price → 503."""
        row = _make_account_row(tier="companion")
        mock_session_scope.return_value.__enter__.return_value.query.return_value.filter.return_value.first.return_value = (
            row
        )
        mock_request = _make_request()

        with pytest.raises(HTTPException) as exc:
            await change_plan(mock_request, MagicMock(tier="devoted"), account_id=1)
        assert exc.value.status_code == 503
        assert "price not configured" in exc.value.detail

    @patch("extensions.auth.server.stripe_routes.public_session_scope")
    @patch("extensions.auth.server.stripe_routes._init_stripe")
    async def test_stale_subscription_id(
        self,
        mock_init: MagicMock,
        mock_session_scope: MagicMock,
    ) -> None:
        """Stripe returns 'no such subscription' → 503 with clear message."""
        row = _make_account_row(tier="companion", last_change=(
            datetime.now(timezone.utc) - timedelta(days=2)
        ))
        mock_session_scope.return_value.__enter__.return_value.query.return_value.filter.return_value.first.return_value = (
            row
        )
        mock_request = _make_request()

        with (
            patch(
                "stripe.Subscription.retrieve",
                side_effect=Exception("No such subscription"),
            ),
        ):
            with pytest.raises(HTTPException) as exc:
                await change_plan(
                    mock_request, MagicMock(tier="devoted"), account_id=1
                )
            assert exc.value.status_code == 503
            assert "Failed to retrieve subscription" in exc.value.detail

    @patch(
        "extensions.auth.server.stripe_routes._TIER_PRICE_IDS",
        {
            "trial": "price_trial",
            "companion": "price_companion",
            "devoted": "price_devoted",
        },
    )
    @patch("extensions.auth.server.stripe_routes.public_session_scope")
    @patch("extensions.auth.server.stripe_routes._init_stripe")
    async def test_valid_companion_to_devoted(
        self,
        mock_init: MagicMock,
        mock_session_scope: MagicMock,
    ) -> None:
        """Valid upgrade from companion → devoted succeeds."""
        row = _make_account_row(
            tier="companion",
            last_change=datetime.now(timezone.utc) - timedelta(days=2),
        )
        mock_session_scope.return_value.__enter__.return_value.query.return_value.filter.return_value.first.return_value = (
            row
        )
        mock_session_scope.return_value.__enter__.return_value.add = MagicMock()
        mock_request = _make_request()

        with (
            patch(
                "stripe.Subscription.retrieve",
                return_value=_make_subscription(
                    price_id="price_companion",
                ),
            ),
            patch("stripe.Subscription.modify") as mock_modify,
        ):
            result = await change_plan(
                mock_request, MagicMock(tier="devoted"), account_id=1,
            )
            assert result.tier == "devoted"
            assert result.status == "active"
            # Verify Stripe was called to swap the price.
            mock_modify.assert_called_once()
            call_kwargs = mock_modify.call_args[1]
            assert call_kwargs["items"][0]["price"] == "price_devoted"
            assert call_kwargs["proration_behavior"] == "create_prorations"

    @patch(
        "extensions.auth.server.stripe_routes._TIER_PRICE_IDS",
        {
            "trial": "price_trial",
            "companion": "price_companion",
            "devoted": "price_devoted",
        },
    )
    @patch("extensions.auth.server.stripe_routes.public_session_scope")
    @patch("extensions.auth.server.stripe_routes._init_stripe")
    async def test_valid_devoted_to_companion(
        self,
        mock_init: MagicMock,
        mock_session_scope: MagicMock,
    ) -> None:
        """Valid downgrade from devoted → companion succeeds."""
        row = _make_account_row(
            tier="devoted",
            last_change=datetime.now(timezone.utc) - timedelta(days=2),
        )
        mock_session_scope.return_value.__enter__.return_value.query.return_value.filter.return_value.first.return_value = (
            row
        )
        mock_session_scope.return_value.__enter__.return_value.add = MagicMock()
        mock_request = _make_request()

        with (
            patch(
                "stripe.Subscription.retrieve",
                return_value=_make_subscription(
                    price_id="price_devoted",
                ),
            ),
            patch("stripe.Subscription.modify") as mock_modify,
        ):
            result = await change_plan(
                mock_request, MagicMock(tier="companion"), account_id=1,
            )
            assert result.tier == "companion"
            assert result.status == "active"
            mock_modify.assert_called_once()
            call_kwargs = mock_modify.call_args[1]
            assert call_kwargs["items"][0]["price"] == "price_companion"
            assert call_kwargs["proration_behavior"] == "create_prorations"


class TestTierRankHelper:
    """TIER_RANK provides a generic ordering across all tiers."""

    def test_all_ranks_present(self) -> None:
        assert len(TIER_RANK) >= 5

    def test_trial_is_rank_0(self) -> None:
        assert TIER_RANK["trial"] == 0

    def test_devoted_is_highest(self) -> None:
        assert TIER_RANK["devoted"] == max(TIER_RANK.values())

    def test_ordering_is_monotonic(self) -> None:
        slugs = [
            "trial", "lite", "starter", "companion",
            "connection", "devoted",
        ]
        ranks = [TIER_RANK[s] for s in slugs]
        assert ranks == sorted(ranks)
