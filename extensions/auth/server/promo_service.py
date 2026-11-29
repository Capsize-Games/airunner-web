"""Promotion code business logic — importable without FastAPI."""

from __future__ import annotations

import datetime
import secrets
from typing import Optional

import stripe
from sqlalchemy import or_, update
from sqlalchemy.orm import Session

from airunner_engine.database.session import public_session_scope
from extensions.auth.server.models import Account
from extensions.auth.server.promotion_code import PromotionCode
from extensions.auth.server.user_promotion import UserPromotion


# Unambiguous alphabet — no 0/O/1/I.
_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
_CODE_LENGTH = 8
_MAX_COLLISION_RETRIES = 5


class PromoError(ValueError):
    """Domain-level promotion code error — router maps to HTTP."""


def generate_code() -> str:
    """Random promo code, groups of 4 separated by dashes."""
    raw = "".join(
        secrets.choice(_CODE_ALPHABET) for _ in range(_CODE_LENGTH)
    )
    chunks = [raw[i : i + 4] for i in range(0, len(raw), 4)]
    return "-".join(chunks)


def create_promotion(
    *,
    tier: Optional[str],
    percent_off: int,
    duration_days: Optional[int],
    max_redemptions: Optional[int],
    expires_at: Optional[datetime.datetime],
    label: Optional[str],
    created_by_account_id: Optional[int],
) -> PromotionCode:
    """Validate, optionally create Stripe coupon, and insert a row.

    Returns the new PromotionCode with its server-generated plaintext
    code.
    """
    if not 1 <= percent_off <= 100:
        raise PromoError("percent_off must be between 1 and 100")
    if percent_off == 100 and not tier:
        raise PromoError(
            "tier is required for 100%-off (fully comped) codes"
        )
    if duration_days is not None and duration_days < 1:
        raise PromoError("duration_days must be positive if set")

    stripe_promo_code_id: Optional[str] = None

    if percent_off < 100:
        key = _get_stripe_key()
        stripe.api_key = key
        try:
            coupon_kwargs: dict = {
                "percent_off": percent_off,
            }
            if duration_days is None:
                coupon_kwargs["duration"] = "forever"
            else:
                months = max(1, duration_days // 30)
                coupon_kwargs.update(
                    duration="repeating", duration_in_months=months,
                )
            coupon = stripe.Coupon.create(**coupon_kwargs)
            spc = stripe.PromotionCode.create(
                coupon=coupon.id,
            )
            stripe_promo_code_id = spc.id
        except stripe.error.StripeError as exc:
            raise PromoError(
                f"Stripe coupon creation failed: {exc}"
            ) from exc

    with public_session_scope() as session:
        safe_tier: Optional[str] = tier if tier else None
        code = _generate_unique_code(session)
        promo = PromotionCode(
            code=code,
            label=label,
            tier=safe_tier,
            percent_off=percent_off,
            duration_days=duration_days,
            max_redemptions=max_redemptions,
            redemption_count=0,
            is_active=True,
            expires_at=expires_at,
            stripe_promotion_code_id=stripe_promo_code_id,
            created_by_account_id=created_by_account_id,
            created_at=datetime.datetime.utcnow(),
        )
        session.add(promo)
        session.flush()
        session.expunge(promo)
        return promo


def revoke_promotion(promotion_id: int) -> None:
    """Set is_active=False — existing grants are untouched."""
    with public_session_scope() as session:
        promo = session.get(PromotionCode, promotion_id)
        if promo is None:
            raise PromoError("Promotion code not found")
        promo.is_active = False
        session.add(promo)


def validate_code(code: str) -> PromotionCode:
    """Check code existence / liveness — raises PromoError on failure."""
    with public_session_scope() as session:
        promo = (
            session.query(PromotionCode)
            .filter(PromotionCode.code == code.upper().strip())
            .first()
        )
        if promo is None:
            raise PromoError("Invalid promotion code")
        if not promo.is_active:
            raise PromoError("This promotion code is no longer active")
        if (
            promo.max_redemptions is not None
            and promo.redemption_count >= promo.max_redemptions
        ):
            raise PromoError(
                "This promotion code has reached its redemption limit"
            )
        if promo.expires_at and promo.expires_at < datetime.datetime.utcnow():
            raise PromoError("This promotion code has expired")
        session.expunge(promo)
        return promo


def redeem_code(
    code: str,
    account_id: int,
    *,
    _session: Optional[Session] = None,
) -> UserPromotion:
    """Atomically validate and redeem a promotion code.

    Returns the UserPromotion audit row.  For 100%-off codes also
    writes Account billing fields directly.

    Pass _session to reuse an existing transaction (e.g. from
    register(), where the Account row is not yet committed).  When
    omitted, opens its own public_session_scope().
    """
    clean = code.upper().strip()
    now = datetime.datetime.utcnow()

    def _do_redeem(session: Session) -> UserPromotion:
        # Atomically increment redemption_count under guard.
        # NULL max_redemptions means "unlimited" — the IS NULL
        # branch keeps the row matchable.
        result = session.execute(
            update(PromotionCode)
            .where(
                PromotionCode.code == clean,
                PromotionCode.is_active.is_(True),
                or_(
                    PromotionCode.max_redemptions.is_(None),
                    PromotionCode.redemption_count
                    < PromotionCode.max_redemptions,
                ),
            )
            .values(redemption_count=PromotionCode.redemption_count + 1)
        )
        if result.rowcount != 1:
            try:
                validate_code(clean)
            except PromoError as exc:
                raise PromoError(str(exc)) from exc
            raise PromoError(
                "This promotion code has reached its redemption limit"
            )

        promo = (
            session.query(PromotionCode)
            .filter(PromotionCode.code == clean)
            .first()
        )
        if promo is None:  # pragma: no cover
            raise PromoError("Promotion code vanished unexpectedly")

        if promo.expires_at and promo.expires_at < now:
            raise PromoError("This promotion code has expired")

        existing = (
            session.query(UserPromotion)
            .filter(
                UserPromotion.promotion_id == promo.id,
                UserPromotion.account_id == account_id,
            )
            .first()
        )
        if existing is not None:
            raise PromoError("You have already redeemed this code")

        grant_expires: Optional[datetime.datetime] = None
        if promo.duration_days is not None:
            grant_expires = now + datetime.timedelta(
                days=promo.duration_days
            )

        user_promo = UserPromotion(
            promotion_id=promo.id,
            account_id=account_id,
            redeemed_at=now,
            tier_granted=promo.tier,
            percent_off_granted=promo.percent_off,
            grant_expires_at=grant_expires,
        )
        session.add(user_promo)

        if promo.percent_off == 100:
            account = session.get(Account, account_id)
            if account is None:
                raise PromoError("Account not found")
            account.stripe_subscription_tier = promo.tier
            account.stripe_subscription_status = "promo"
            account.stripe_current_period_end = grant_expires
            session.add(account)

        session.flush()
        session.expunge(user_promo)
        return user_promo

    if _session is not None:
        return _do_redeem(_session)
    with public_session_scope() as session:
        return _do_redeem(session)


# ── Helpers ────────────────────────────────────────────────────────


def _get_stripe_key() -> str:
    import os

    key = os.getenv("STRIPE_API_KEY", "")
    if not key:
        raise PromoError("Stripe is not configured")
    return key


def _generate_unique_code(session) -> str:
    """Generate a code string not already in the database."""
    for _ in range(_MAX_COLLISION_RETRIES):
        candidate = generate_code()
        existing = (
            session.query(PromotionCode)
            .filter(PromotionCode.code == candidate)
            .first()
        )
        if existing is None:
            return candidate
    raise PromoError(
        "Failed to generate a unique code; try again"
    )
