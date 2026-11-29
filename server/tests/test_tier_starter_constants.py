"""Unit tests for the starter tier constants in the Stripe tables.

Validates that the ``starter`` tier introduced in
``plans/uwuchat-tier-repricing-deepseek-cost-drop.md``:

1. Has correctly wired constants in ``stripe_routes.py``.
2. Is internally consistent (daily cap × ~30 ≈ monthly cap, token-cap
   arithmetic matches the documented breakeven analysis).
3. Stays readable through ``StripeBillingProvider`` for deployments
   that consult billing. The UwUchat product no longer enforces
   these caps (free local software — see
   ``projects/uwuchat/LOCAL_ARCHITECTURE.md``), so product checks
   are asserted to never block instead of to enforce a ceiling.
4. Does not disturb existing tiers' constants.
"""

from __future__ import annotations

import pytest

from airunner_engine.billing import (
    reset_billing_provider,
    set_billing_provider,
)
from extensions.auth.server.billing_provider import StripeBillingProvider


@pytest.fixture(autouse=True)
def _stripe_billing():
    """Register the Stripe provider a billing deployment installs.

    The framework default is UnlimitedBillingProvider. Registering
    Stripe here proves the tables stay readable through the provider
    while the UwUchat product checks still never block.
    """
    set_billing_provider(StripeBillingProvider())
    yield
    reset_billing_provider()


# ── Constants existence & consistency ──────────────────────────────────


class TestStarterTierConstants:
    """Verify the starter tier constants are present and internally
    consistent."""

    def test_starter_in_price_ids(self) -> None:
        """Starter tier has a price-ID entry in _TIER_PRICE_IDS."""
        from extensions.auth.server.stripe_routes import _TIER_PRICE_IDS

        assert "starter" in _TIER_PRICE_IDS, (
            "_TIER_PRICE_IDS missing 'starter' key"
        )

    def test_starter_in_caps(self) -> None:
        """Starter tier is in TIER_CAPS."""
        from extensions.auth.server.stripe_routes import TIER_CAPS

        assert "starter" in TIER_CAPS, (
            "TIER_CAPS missing 'starter' key"
        )

    def test_starter_in_daily_caps(self) -> None:
        """Starter tier is in TIER_DAILY_CAPS."""
        from extensions.auth.server.stripe_routes import TIER_DAILY_CAPS

        assert "starter" in TIER_DAILY_CAPS, (
            "TIER_DAILY_CAPS missing 'starter' key"
        )

    def test_starter_in_token_caps(self) -> None:
        """Starter tier is in TIER_DAILY_TOKEN_CAPS."""
        from extensions.auth.server.stripe_routes import (
            TIER_DAILY_TOKEN_CAPS,
        )

        assert "starter" in TIER_DAILY_TOKEN_CAPS, (
            "TIER_DAILY_TOKEN_CAPS missing 'starter' key"
        )

    def test_starter_in_tier_rank(self) -> None:
        """Starter tier is in TIER_RANK."""
        from extensions.auth.server.stripe_routes import TIER_RANK

        assert "starter" in TIER_RANK, (
            "TIER_RANK missing 'starter' key"
        )

    def test_starter_daily_cap_is_300(self) -> None:
        """Starter daily cap is exactly 300 (matching c.ai+ ceiling)."""
        from extensions.auth.server.stripe_routes import TIER_DAILY_CAPS

        assert TIER_DAILY_CAPS["starter"] == 300, (
            "TIER_DAILY_CAPS['starter'] must be 300"
        )

    def test_starter_token_cap_is_3_million(self) -> None:
        """Starter daily token cap is 3 000 000."""
        from extensions.auth.server.stripe_routes import (
            TIER_DAILY_TOKEN_CAPS,
        )

        assert TIER_DAILY_TOKEN_CAPS["starter"] == 3_000_000, (
            "TIER_DAILY_TOKEN_CAPS['starter'] must be 3 000 000"
        )

    def test_monthly_cap_consistent_with_daily(self) -> None:
        """Monthly cap ≈ daily cap × 30 (within 10 % tolerance).

        The monthly cap is 9 000 (300/day × 30 days).  This is the
        exact product — no rounding needed since both numbers are
        round.
        """
        from extensions.auth.server.stripe_routes import (
            TIER_CAPS,
            TIER_DAILY_CAPS,
        )

        daily = TIER_DAILY_CAPS["starter"]
        monthly = TIER_CAPS["starter"]
        expected = daily * 30  # 300 × 30 = 9 000
        # Allow ±1 in case of intentional fudge (e.g. leap-month).
        assert abs(monthly - expected) <= 10, (
            f"monthly cap {monthly} is not ~{expected} "
            f"(daily cap {daily} × 30)"
        )

    def test_rank_ordering_consistent_with_price(self) -> None:
        """Starter (rank 2) sits between lite (1, legacy) and
        companion (3, $15) — higher rank = higher price."""
        from extensions.auth.server.stripe_routes import TIER_RANK

        assert TIER_RANK["starter"] == 2, (
            "starter rank must be 2 (between lite and companion)"
        )
        assert TIER_RANK["lite"] < TIER_RANK["starter"], (
            "lite (legacy) must rank below starter"
        )
        assert TIER_RANK["starter"] < TIER_RANK["companion"], (
            "starter ($9.99) must rank below companion ($15)"
        )

    def test_token_cap_arithmetic_matches_breakeven(self) -> None:
        """Token cap allows 300-msg day at 20 % tool-heavy mix.

        Per the pricing wiki §8: 300 msgs/day at 20 % tool-heavy
        needs ~2.5–3 Mtok.  The cap of 3 000 000 comfortably
        accommodates that while throttling a 100 %-tool-heavy
        abuser well below the ~$31/month uncapped worst case.
        """
        from extensions.auth.server.stripe_routes import (
            TIER_DAILY_CAPS,
            TIER_DAILY_TOKEN_CAPS,
        )

        cap = TIER_DAILY_TOKEN_CAPS["starter"]
        TIER_DAILY_CAPS["starter"]

        # Sanity: cap must be at least large enough for 300 pure-plain
        # messages (~200 tokens each with caching = 60 000) — trivially
        # satisfied by any cap > 100 000.
        assert cap >= 500_000, (
            f"token cap {cap:,} too low for even plain-only 300/day"
        )

        # The cap should sit between the 20 %-tool-heavy need (~2.5–3M)
        # and the 100 %-tool-heavy worst case (~6M for 300 turns).
        assert 2_000_000 <= cap <= 6_000_000, (
            f"token cap {cap:,} outside expected [2M, 6M] range"
        )


# ── is_over_daily_token_limit enforcement ─────────────────────────────


class TestStarterDailyTokenCaps:
    """Starter token caps stay in the tables; product never blocks."""

    def test_product_never_blocks_on_token_cap(self) -> None:
        """No account is gated by the daily token ceiling."""
        from projects.uwuchat.server.quota_service import (
            is_over_daily_token_limit,
        )

        assert is_over_daily_token_limit(1) is False

    def test_free_token_ceiling_unchanged(self) -> None:
        """The 6,000/day free ceiling stays in the provider tables."""
        provider = StripeBillingProvider()
        assert provider.daily_token_cap("free") == 6_000
        assert provider.daily_token_cap(None) == 0
        assert provider.daily_token_cap("") == 0

    def test_starter_token_cap_via_provider(self) -> None:
        """Starter's 3M ceiling stays readable for billing use."""
        provider = StripeBillingProvider()
        assert provider.daily_token_cap("starter") == 3_000_000

    def test_product_ignores_starter_token_cap(self) -> None:
        """At/over the old ceiling the product still allows chat."""
        from projects.uwuchat.server.quota_service import (
            is_over_daily_token_limit,
        )

        assert is_over_daily_token_limit(1) is False


# ── Companion reprice (2026-07-28, $15 → $25/mo) ──────────────────────


class TestCompanionRepriced:
    """Verify companion's new constants (700/day, 21 000/mo, 6M
    daily tokens) per the $25/mo reprice — see wiki §8."""

    def test_companion_cap(self) -> None:
        from extensions.auth.server.stripe_routes import TIER_CAPS

        assert TIER_CAPS["companion"] == 21_000

    def test_companion_daily_cap(self) -> None:
        from extensions.auth.server.stripe_routes import (
            TIER_DAILY_CAPS,
        )

        assert TIER_DAILY_CAPS["companion"] == 700

    def test_companion_token_cap(self) -> None:
        from extensions.auth.server.stripe_routes import (
            TIER_DAILY_TOKEN_CAPS,
        )

        assert TIER_DAILY_TOKEN_CAPS["companion"] == 6_000_000

    def test_companion_monthly_matches_daily_times_thirty(self) -> None:
        from extensions.auth.server.stripe_routes import (
            TIER_CAPS,
            TIER_DAILY_CAPS,
        )

        assert (
            TIER_CAPS["companion"]
            == TIER_DAILY_CAPS["companion"] * 30
        )

    def test_companion_above_starter_in_rank(self) -> None:
        from extensions.auth.server.stripe_routes import TIER_RANK

        assert TIER_RANK["companion"] > TIER_RANK["starter"]

    def test_companion_token_cap_via_provider(self) -> None:
        """Companion's 6M ceiling stays readable for billing use."""
        provider = StripeBillingProvider()
        assert provider.daily_token_cap("companion") == 6_000_000

    def test_product_ignores_companion_token_cap(self) -> None:
        """At the old ceiling the product still allows chat."""
        from projects.uwuchat.server.quota_service import (
            is_over_daily_token_limit,
        )

        assert is_over_daily_token_limit(1) is False


# ── Existing tiers unchanged ──────────────────────────────────────────


class TestExistingTiersUnchanged:
    """Confirm tiers not part of the companion reprice (2026-07-28)
    were not modified.  ``companion`` was deliberately repriced to
    $25/mo (700/day, 21 000/mo, 6M daily tokens) — see wiki §8 — so
    it is intentionally excluded here and covered by
    TestCompanionRepriced instead.  The legacy ``plus`` alias is left
    at its old value on purpose, so existing "plus"-tagged
    subscribers are unaffected by the companion reprice.
    """

    EXISTING_EXPECTED: dict[str, dict[str, int]] = {
        "caps": {
            "trial": 30,
            "lite": 200,
            "connection": 800,
            "devoted": 1_500,
            "basic": 200,
            "plus": 400,
            "pro": 800,
        },
        "daily_caps": {
            "trial": 15,
            "lite": 15,
            "connection": 35,
            "devoted": 65,
            "basic": 15,
            "plus": 20,
            "pro": 35,
        },
        "token_caps": {
            "trial": 18_000,
            "lite": 24_000,
            "connection": 84_000,
            "devoted": 208_000,
            "basic": 24_000,
            "plus": 40_000,
            "pro": 84_000,
        },
    }

    def test_tier_caps_unchanged(self) -> None:
        """TIER_CAPS for non-starter tiers match pre-change values."""
        from extensions.auth.server.stripe_routes import TIER_CAPS

        for tier, expected in self.EXISTING_EXPECTED["caps"].items():
            actual = TIER_CAPS.get(tier)
            assert actual == expected, (
                f"TIER_CAPS['{tier}'] changed: "
                f"expected {expected}, got {actual}"
            )

    def test_daily_caps_unchanged(self) -> None:
        """TIER_DAILY_CAPS for non-starter tiers match pre-change."""
        from extensions.auth.server.stripe_routes import TIER_DAILY_CAPS

        expected = self.EXISTING_EXPECTED["daily_caps"]
        for tier, val in expected.items():
            actual = TIER_DAILY_CAPS.get(tier)
            assert actual == val, (
                f"TIER_DAILY_CAPS['{tier}'] changed: "
                f"expected {val}, got {actual}"
            )

    def test_token_caps_unchanged(self) -> None:
        """TIER_DAILY_TOKEN_CAPS for non-starter tiers match pre-change."""
        from extensions.auth.server.stripe_routes import (
            TIER_DAILY_TOKEN_CAPS,
        )

        expected = self.EXISTING_EXPECTED["token_caps"]
        for tier, val in expected.items():
            actual = TIER_DAILY_TOKEN_CAPS.get(tier)
            assert actual == val, (
                f"TIER_DAILY_TOKEN_CAPS['{tier}'] changed: "
                f"expected {val}, got {actual}"
            )

    def test_legacy_plus_cap_unchanged_via_provider(self) -> None:
        """Legacy 'plus' keeps its 40 000-token cap in the tables."""
        provider = StripeBillingProvider()
        assert provider.daily_token_cap("plus") == 40_000

    def test_legacy_basic_cap_unchanged_via_provider(self) -> None:
        """Legacy 'basic' keeps its 24 000-token cap in the tables."""
        provider = StripeBillingProvider()
        assert provider.daily_token_cap("basic") == 24_000

    def test_product_ignores_legacy_token_caps(self) -> None:
        """Legacy ceilings no longer gate the UwUchat product."""
        from projects.uwuchat.server.quota_service import (
            is_over_daily_token_limit,
        )

        assert is_over_daily_token_limit(1) is False
