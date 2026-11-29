"""Unit / integration tests for promotion code service layer.

Tests business logic (validate, redeem, atomicity) without routing
through HTTP — uses the database directly via public_session_scope.
"""

from __future__ import annotations

import datetime

import pytest
from sqlalchemy import text

from airunner_engine.database.session import (
    public_session_scope,
    reset_engine,
)
from airunner_engine.contract_enums import ModelService
from extensions.auth.server.promo_service import (
    PromoError,
    create_promotion,
    generate_code,
    redeem_code,
    revoke_promotion,
    validate_code,
)
from extensions.auth.server.promotion_code import PromotionCode
from extensions.auth.server.user_promotion import UserPromotion


def _seed_code(**overrides) -> PromotionCode:
    """Insert a PromotionCode row directly and return it."""
    now = datetime.datetime.utcnow()
    expiry = now + datetime.timedelta(days=30)
    defaults = {
        "code": generate_code(),
        "tier": "companion",
        "percent_off": 100,
        "duration_days": 90,
        "max_redemptions": 5,
        "redemption_count": 0,
        "is_active": True,
        "expires_at": expiry,
        "stripe_promotion_code_id": None,
        "created_by_account_id": None,
        "created_at": now,
    }
    defaults.update(overrides)
    with public_session_scope() as session:
        promo = PromotionCode(**defaults)
        session.add(promo)
        session.flush()
        code = promo.code
    # Fetch a fresh instance from the DB — don't call validate_code
    # since the seeded code may be intentionally invalid.
    with public_session_scope() as session:
        row = (
            session.query(PromotionCode)
            .filter(PromotionCode.code == code)
            .one()
        )
        session.expunge(row)
        return row


# ── generate_code ───────────────────────────────────────────────


def test_generate_code_format() -> None:
    """Generated codes use XXXX-XXXX format, no ambiguous chars."""
    for _ in range(20):
        c = generate_code()
        assert len(c) == 9  # XXXX-XXXX
        assert c[4] == "-"
        for ch in c.replace("-", ""):
            assert ch not in "0O1I"


# ── validate_code ───────────────────────────────────────────────


def test_validate_active_code(_db: str) -> None:
    """A fresh, active code passes validation."""
    reset_engine()
    promo = _seed_code()
    result = validate_code(promo.code)
    assert result.code == promo.code
    assert result.is_active is True


def test_validate_inactive_code(_db: str) -> None:
    """An inactive code raises PromoError."""
    reset_engine()
    promo = _seed_code(is_active=False)
    with pytest.raises(PromoError, match="no longer active"):
        validate_code(promo.code)


def test_validate_expired_code(_db: str) -> None:
    """An expired code raises PromoError."""
    reset_engine()
    past = datetime.datetime.utcnow() - datetime.timedelta(days=1)
    promo = _seed_code(expires_at=past)
    with pytest.raises(PromoError, match="expired"):
        validate_code(promo.code)


def test_validate_nonexistent_code(_db: str) -> None:
    """A code that doesn't exist raises PromoError."""
    reset_engine()
    with pytest.raises(PromoError, match="Invalid promotion code"):
        validate_code("ZZZZ-ZZZZ")


def test_validate_at_redemption_limit(_db: str) -> None:
    """A code at its max_redemptions raises PromoError."""
    reset_engine()
    promo = _seed_code(max_redemptions=1, redemption_count=1)
    with pytest.raises(PromoError, match="limit"):
        validate_code(promo.code)


# ── redeem_code ─────────────────────────────────────────────────


def test_redeem_creates_user_promotion_row(_db: str) -> None:
    """Redeeming creates a UserPromotion record with a snapshot."""
    reset_engine()
    # Create a test account row first.
    from extensions.auth.server.models import Account

    with public_session_scope() as session:
        acct = Account(
            email="promo-test@example.com",
            username="promo_test",
            password_hash="hash",
            tenant_schema="tenant_promo_test",
            auth_provider=ModelService.LOCAL.value,
        )
        session.add(acct)
        session.flush()
        account_id = acct.id

    promo = _seed_code()
    user_promo = redeem_code(promo.code, account_id)
    assert user_promo.tier_granted == promo.tier
    assert user_promo.percent_off_granted == promo.percent_off


def test_redeem_sets_account_billing_for_100_percent(_db: str) -> None:
    """A 100%-off code writes tier + status + period_end to Account."""
    reset_engine()
    from extensions.auth.server.models import Account

    with public_session_scope() as session:
        acct = Account(
            email="billing-test@example.com",
            username="billing_test",
            password_hash="hash",
            tenant_schema="tenant_billing",
            auth_provider=ModelService.LOCAL.value,
        )
        session.add(acct)
        session.flush()
        account_id = acct.id

    promo = _seed_code(percent_off=100, tier="devoted")
    redeem_code(promo.code, account_id)

    with public_session_scope() as session:
        acct = session.get(Account, account_id)
        assert acct.stripe_subscription_tier == "devoted"
        assert acct.stripe_subscription_status == "promo"
        assert acct.stripe_current_period_end is not None


def test_redeem_rejected_already_redeemed(_db: str) -> None:
    """Same account redeeming a code twice is rejected."""
    reset_engine()
    from extensions.auth.server.models import Account

    with public_session_scope() as session:
        acct = Account(
            email="double@example.com",
            username="double_test",
            password_hash="hash",
            tenant_schema="tenant_double",
            auth_provider=ModelService.LOCAL.value,
        )
        session.add(acct)
        session.flush()
        account_id = acct.id

    promo = _seed_code()
    redeem_code(promo.code, account_id)
    with pytest.raises(PromoError, match="already redeemed"):
        redeem_code(promo.code, account_id)


def test_redeem_rejected_expired_code(_db: str) -> None:
    """An expired code cannot be redeemed."""
    reset_engine()
    from extensions.auth.server.models import Account

    with public_session_scope() as session:
        acct = Account(
            email="expired@example.com",
            username="expired_test",
            password_hash="hash",
            tenant_schema="tenant_expired",
            auth_provider=ModelService.LOCAL.value,
        )
        session.add(acct)
        session.flush()
        account_id = acct.id

    past = datetime.datetime.utcnow() - datetime.timedelta(days=1)
    promo = _seed_code(expires_at=past)
    with pytest.raises(PromoError, match="expired"):
        redeem_code(promo.code, account_id)


def test_redeem_increments_redemption_count(_db: str) -> None:
    """redemption_count is incremented after a successful redeem."""
    reset_engine()
    from extensions.auth.server.models import Account

    with public_session_scope() as session:
        acct = Account(
            email="counter@example.com",
            username="counter_test",
            password_hash="hash",
            tenant_schema="tenant_counter",
            auth_provider=ModelService.LOCAL.value,
        )
        session.add(acct)
        session.flush()
        account_id = acct.id

    promo = _seed_code(max_redemptions=3)
    old_count = promo.redemption_count
    redeem_code(promo.code, account_id)

    with public_session_scope() as session:
        p = session.get(PromotionCode, promo.id)
        assert p.redemption_count == old_count + 1


def test_redeem_unlimited_code_succeeds(_db: str) -> None:
    """A code with max_redemptions=None (unlimited) can be redeemed."""
    reset_engine()
    from extensions.auth.server.models import Account

    with public_session_scope() as session:
        acct = Account(
            email="unlimited@example.com",
            username="unlimited_test",
            password_hash="hash",
            tenant_schema="tenant_unlimited",
            auth_provider=ModelService.LOCAL.value,
        )
        session.add(acct)
        session.flush()
        account_id = acct.id

    promo = _seed_code(max_redemptions=None)
    user_promo = redeem_code(promo.code, account_id)
    assert user_promo.tier_granted == promo.tier

    # Redeeming again by same account should be rejected.
    with pytest.raises(PromoError, match="already redeemed"):
        redeem_code(promo.code, account_id)


def test_redeem_with_session_reuse_sees_uncommitted_account(
    _db: str,
) -> None:
    """redeem_code(_session=...) uses the caller's transaction.

    This simulates the register() flow where the Account is flushed
    but not yet committed — the shared session lets redeem_code see
    the pending row.
    """
    reset_engine()
    from extensions.auth.server.models import Account

    with public_session_scope() as session:
        acct = Account(
            email="session-reuse@example.com",
            username="session_reuse",
            password_hash="hash",
            tenant_schema="tenant_session_reuse",
            auth_provider=ModelService.LOCAL.value,
        )
        session.add(acct)
        session.flush()
        account_id = acct.id

        promo = _seed_code()
        user_promo = redeem_code(
            promo.code, account_id, _session=session,
        )
        assert user_promo.tier_granted == promo.tier

        # Account billing fields were written inside the shared
        # session.
        refreshed = session.get(Account, account_id)
        assert refreshed.stripe_subscription_tier == promo.tier
        assert refreshed.stripe_subscription_status == "promo"


# ── revoke_promotion ────────────────────────────────────────────


def test_revoke_sets_inactive(_db: str) -> None:
    """revoke sets is_active=False but leaves existing grants alone."""
    reset_engine()
    promo = _seed_code()
    revoke_promotion(promo.id)
    # Validate now fails.
    with pytest.raises(PromoError, match="no longer active"):
        validate_code(promo.code)
    # Redemption count and other fields are untouched.
    with public_session_scope() as session:
        p = session.get(PromotionCode, promo.id)
        assert p.is_active is False
        assert p.redemption_count == promo.redemption_count


def test_revoke_nonexistent_raises(_db: str) -> None:
    """Revoking a missing code raises PromoError."""
    reset_engine()
    with pytest.raises(PromoError, match="not found"):
        revoke_promotion(99999)


# ── create_promotion ────────────────────────────────────────────


def test_create_promotion_requires_tier_for_100_percent(_db: str) -> None:
    """100%-off code without a tier rejects."""
    reset_engine()
    with pytest.raises(PromoError, match="tier is required"):
        create_promotion(
            tier=None,
            percent_off=100,
            duration_days=30,
            max_redemptions=None,
            expires_at=None,
            label=None,
            created_by_account_id=None,
        )


def test_create_promotion_rejects_invalid_percent(_db: str) -> None:
    """percent_off must be 1-100."""
    reset_engine()
    with pytest.raises(PromoError, match="between 1 and 100"):
        create_promotion(
            tier="companion",
            percent_off=0,
            duration_days=30,
            max_redemptions=None,
            expires_at=None,
            label=None,
            created_by_account_id=None,
        )
    with pytest.raises(PromoError, match="between 1 and 100"):
        create_promotion(
            tier="companion",
            percent_off=101,
            duration_days=30,
            max_redemptions=None,
            expires_at=None,
            label=None,
            created_by_account_id=None,
        )
