"""Stripe billing routes — mounted at /api/v1/auth/stripe.

Endpoints:
  POST /checkout     — create a Checkout Session (returns redirect URL)
  POST /portal       — create a Customer Portal session (manage/cancel)
  GET  /status       — current subscription tier + status
  POST /change-plan  — change subscription tier (upgrade/downgrade)
  POST /webhook      — Stripe webhook receiver (no auth, sig-verified)
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone

import stripe
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError

from airunner_engine.database.session import public_session_scope
from extensions.auth.server.dependencies import require_auth, require_superuser
from extensions.auth.server.limiter import limiter
from extensions.auth.server.models import Account
from extensions.auth.server.stripe_event import (
    STATUS_PROCESSED,
    StripeEvent,
)

router = APIRouter()

_TIER_PRICE_IDS: dict[str, str] = {
    # trial: $5 one-time, 3-day subscription with cancel_at_period_end.
    # Set up in Stripe as a recurring $5/3-day price — NOT a one-time payment,
    # so our subscription webhooks handle activation and expiry automatically.
    "trial": os.getenv("STRIPE_TRIAL_PRICE_ID", ""),
    "starter": os.getenv("STRIPE_STARTER_PRICE_ID", ""),
    "lite": os.getenv("STRIPE_LITE_PRICE_ID", ""),
    "companion": os.getenv("STRIPE_COMPANION_PRICE_ID", ""),
    "connection": os.getenv("STRIPE_CONNECTION_PRICE_ID", ""),
    "devoted": os.getenv("STRIPE_DEVOTED_PRICE_ID", ""),
}

# Number of billing-period days per tier. Read through
# StripeBillingProvider by deployments that consult billing; the
# UwUchat product no longer does (free local software).
# Imported from the shared module (eliminates circular import).
from .stripe_shared import TIER_PERIOD_DAYS

TIER_CAPS: dict[str, int] = {
    # free: no-tier allowance, 20 messages/month (wiki §4: the "Free
    # trial" row). Held by no subscription. A billing deployment may
    # apply it to tierless accounts; UwUchat does not. Below trial
    # (30/3d) so the $5 trial stays an upgrade. Not purchasable.
    "free": 20,
    # trial: 30 messages over 3 days (adjust via STRIPE_TRIAL_PRICE_ID setup)
    "trial": 30,
    # starter: 300/day × 30 days = 9 000.  The daily cap is the real
    # constraint (§3 of the pricing wiki); this monthly number is a
    # consistent upper bound that spans the shortest calendar month.
    "starter": 9_000,
    "lite": 200,
    # companion: 700/day × 30 days = 21 000 (repriced to $25/mo —
    # see wiki §8 for the methodology, same as starter).
    "companion": 21_000,
    "connection": 800,
    "devoted": 1_500,
    # Legacy aliases for existing subscribers during migration.
    "basic": 200,
    "plus": 400,
    "pro": 800,
}

TIER_DAILY_CAPS: dict[str, int] = {
    # free: 5/day (wiki §4); the binding constraint for free accounts.
    "free": 5,
    "trial": 15,
    # starter: matches Character.AI's c.ai+ rate-limit ceiling.
    "starter": 300,
    "lite": 15,
    # companion: repriced to $25/mo — see wiki §8 methodology.
    "companion": 700,
    "connection": 35,
    "devoted": 65,
    # Legacy aliases.
    "basic": 15,
    "plus": 20,
    "pro": 35,
}

# Daily token ceiling per tier (input + output combined).
#
# starter arithmetic (see wiki §8 breakeven analysis):
#   Target: 300 msgs/day at 20 % tool-heavy mix → ~2.5–3 Mtok/day.
#   Cap of 3 000 000 tokens allows the full 300-msg day at 20 %
#   tool-heavy, while throttling a pathological 100 %-tool-heavy
#   user at ~150 turns (costing ~$0.62/day, ~$18.50/month) — well
#   below the ~$1/day ($31/month) uncapped worst-case cost.
#
# companion arithmetic (repriced to $25/mo, same methodology):
#   Target: 700 msgs/day at ~20 % tool-heavy mix → ~6.1 Mtok/day.
#   Cap of 6 000 000 tokens covers that mix; a pathological
#   100 %-tool-heavy user is throttled at ~142 turns (costing
#   ~$0.59/day, ~$17.72/month) — well under the $25 price.
TIER_DAILY_TOKEN_CAPS: dict[str, int] = {
    # free: 5 turns x ~1,200 tokens/turn, the trial ratio (18k/15).
    "free": 6_000,
    "trial": 18_000,
    "starter": 3_000_000,
    "lite": 24_000,
    "companion": 6_000_000,
    "connection": 84_000,
    "devoted": 208_000,
    # Legacy aliases.
    "basic": 24_000,
    "plus": 40_000,
    "pro": 84_000,
}

# Ordered ranking for tier comparisons (lower = cheaper).
# Used to classify upgrade vs. downgrade generically across all tiers.
# trial is rank 0 but is intentionally excluded as a valid downgrade
# target for paid tiers (enforced in change-plan endpoint logic).
TIER_RANK: dict[str, int] = {
    "trial": 0,
    "lite": 1,
    "starter": 2,
    "companion": 3,
    "connection": 4,
    "devoted": 5,
}


class CheckoutRequest(BaseModel):
    tier: str  # basic | plus | pro
    promo_code: str = ""


class StatusResponse(BaseModel):
    tier: str | None = None
    status: str | None = None
    current_period_end: str | None = None


class VerifySessionRequest(BaseModel):
    session_id: str


class ChangePlanRequest(BaseModel):
    tier: str  # Destination tier slug


class ChangePlanResponse(BaseModel):
    tier: str
    status: str
    current_period_end: str | None = None


# ── Helpers ────────────────────────────────────────────────────────────


def _init_stripe() -> None:
    key = os.getenv("STRIPE_API_KEY", "")
    if not key:
        raise HTTPException(503, "Stripe not configured")
    stripe.api_key = key

    # Fail loud at startup when Stripe billing is configured but the
    # webhook secret is missing — mirroring the JWT dev-secret guard.
    # Without this, the webhook endpoint silently degrades to accepting
    # any payload with an empty-key HMAC that anyone can forge.
    webhook_secret = os.getenv("STRIPE_WEBHOOK_SECRET", "").strip()
    if not webhook_secret:
        logging.getLogger(__name__).critical(
            "STRIPE_WEBHOOK_SECRET is unset or empty — the /webhook "
            "endpoint CANNOT verify incoming events and will reject "
            "all of them.  Set STRIPE_WEBHOOK_SECRET to the signing "
            "secret from the Stripe Dashboard (Developers → Webhooks)."
        )


# Imported from shared module (eliminates circular import with webhook).
from .stripe_shared import (
    load_account_billing as _load_account_billing,
    save_customer_id as _save_customer_id,
)


def _get_or_create_customer(account_id: int) -> str:
    existing_id, email, username = _load_account_billing(account_id)
    if existing_id:
        return existing_id
    customer = stripe.Customer.create(
        email=email,
        name=username,
        metadata={"account_id": str(account_id)},
    )
    customer_id = customer["id"]
    _save_customer_id(account_id, customer_id)
    return customer_id


def _tier_from_price(price_id: str) -> str | None:
    from .stripe_shared import tier_from_price

    return tier_from_price(price_id, _TIER_PRICE_IDS)


# ── Routes ─────────────────────────────────────────────────────────────


@router.post("/checkout")
@limiter.limit("10/hour")
async def create_checkout(
    request: Request,
    body: CheckoutRequest,
    account_id: int = Depends(require_auth),
) -> dict:
    """Create a Stripe Checkout Session for a subscription tier."""
    if body.tier not in _TIER_PRICE_IDS:
        raise HTTPException(400, f"Unknown tier: {body.tier}")
    price_id = _TIER_PRICE_IDS[body.tier]
    if not price_id:
        raise HTTPException(503, f"{body.tier} price not configured")
    site = os.getenv("AIRUNNER_SITE_URL", "http://localhost:5173")
    _init_stripe()

    # Validate promo code if supplied; apply discount at Checkout.
    promo_discounts: list[dict] = []
    promo_code_clean = body.promo_code.strip()
    if promo_code_clean:
        from extensions.auth.server.promo_service import (
            PromoError,
            validate_code,
        )
        try:
            promo = validate_code(promo_code_clean)
        except PromoError as exc:
            raise HTTPException(400, str(exc)) from exc
        if promo.percent_off == 100:
            raise HTTPException(
                400,
                "100%-off codes cannot be applied at checkout. "
                "Use the Redeem button in Account Settings instead.",
            )
        if promo.stripe_promotion_code_id:
            promo_discounts.append({
                "promotion_code": promo.stripe_promotion_code_id,
            })

    try:
        customer_id = _get_or_create_customer(account_id)
    except Exception:
        import traceback
        traceback.print_exc()
        raise HTTPException(503, "Stripe customer creation failed")
    # Trial is a one-time payment ($5 / 3 days). Other tiers are
    # recurring subscriptions billed monthly.
    is_trial = body.tier == "trial"
    checkout_kwargs: dict = {
        "customer": customer_id,
        "line_items": [{"price": price_id, "quantity": 1}],
        "mode": "payment" if is_trial else "subscription",
        "success_url": (
            f"{site}/subscribe/success"
            "?session_id={CHECKOUT_SESSION_ID}"
        ),
        "cancel_url": f"{site}/subscribe/cancel",
        "metadata": {
            "account_id": str(account_id),
            "tier": body.tier,
        },
    }
    if promo_code_clean:
        checkout_kwargs["metadata"]["promo_code"] = promo_code_clean
    if promo_discounts:
        checkout_kwargs["discounts"] = promo_discounts
    try:
        checkout = stripe.checkout.Session.create(**checkout_kwargs)
    except Exception:
        import traceback
        traceback.print_exc()
        raise HTTPException(503, "Stripe checkout failed")
    return {"checkout_url": checkout["url"]}


@router.post("/portal")
@limiter.limit("20/hour")
async def create_portal(
    request: Request,
    account_id: int = Depends(require_auth),
) -> dict:
    """Create a Stripe Customer Portal session."""
    site = os.getenv("AIRUNNER_SITE_URL", "http://localhost:5173")
    _init_stripe()
    existing_id, _, _ = _load_account_billing(account_id)
    if not existing_id:
        raise HTTPException(400, "No active subscription")
    portal = stripe.billing_portal.Session.create(
        customer=existing_id,
        return_url=f"{site}/settings",
    )
    return {"portal_url": portal["url"]}


@router.get("/status")
async def subscription_status(
    account_id: int = Depends(require_auth),
) -> StatusResponse:
    """Return the current subscription status for the authenticated user."""
    with public_session_scope() as session:
        row = session.query(Account).filter(
            Account.id == account_id
        ).first()
        if row is None:
            raise HTTPException(404, "Account not found")
        return StatusResponse(
            tier=row.stripe_subscription_tier,
            status=row.stripe_subscription_status,
            current_period_end=(
                row.stripe_current_period_end.isoformat()
                if row.stripe_current_period_end
                else None
            ),
        )


def _is_payment_intent_refunded(pi: object) -> bool:
    """Return True when a Stripe PaymentIntent dict reflects a refund or cancel."""
    if not isinstance(pi, dict):
        return False
    if pi.get("status") == "canceled":
        return True
    latest_charge = pi.get("latest_charge")
    if isinstance(latest_charge, dict):
        if latest_charge.get("refunded") or (
            int(latest_charge.get("amount_refunded") or 0) > 0
        ):
            return True
    charges_obj = pi.get("charges")
    if isinstance(charges_obj, dict):
        for charge in charges_obj.get("data", []) or []:
            if isinstance(charge, dict) and (
                charge.get("refunded")
                or int(charge.get("amount_refunded") or 0) > 0
            ):
                return True
    return False


@router.post("/verify-session")
async def verify_checkout_session(
    request: Request,
    body: VerifySessionRequest,
    account_id: int = Depends(require_auth),
) -> StatusResponse:
    """Verify a Stripe checkout session and immediately record the tier.

    Stripe redirects the user back to /subscribe/success before the
    async webhook fires.  This endpoint retrieves the session from
    Stripe synchronously so the client can confirm the subscription
    without a race condition.
    """
    _init_stripe()
    session_id = (body.session_id or "").strip()
    if not session_id:
        raise HTTPException(400, "Invalid session_id")

    session_claim_id = f"checkout_session:{session_id}"
    with public_session_scope() as db:
        already_redeemed = (
            db.query(StripeEvent)
            .filter(StripeEvent.stripe_event_id == session_claim_id)
            .first()
        )
        if (
            already_redeemed is not None
            and already_redeemed.status == STATUS_PROCESSED
        ):
            raise HTTPException(
                409, "Checkout session has already been verified"
            )

    try:
        session = stripe.checkout.Session.retrieve(session_id)
    except Exception:
        raise HTTPException(400, "Invalid session_id")

    if "status" in session and session.get("status") not in (None, "complete"):
        raise HTTPException(400, "Checkout session is not complete")

    payment_status = session.get("payment_status", "")
    if payment_status not in ("paid", "no_payment_required"):
        raise HTTPException(400, "Payment not completed")

    metadata = session.get("metadata", {})
    tier = metadata.get("tier")
    if not tier:
        raise HTTPException(400, "No tier in session metadata")

    # The session must belong to the calling account — otherwise any
    # authenticated user who obtains another account's session_id
    # (leaked via referrer/history, or an old session of their own)
    # could apply that session's paid tier to themselves for free.
    session_account_id = int(metadata.get("account_id", 0) or 0)
    if session_account_id != account_id:
        raise HTTPException(403, "Session does not belong to this account")

    sub_id = session.get("subscription")
    effective_status = "active"
    period_end: datetime | None = None

    if sub_id:
        try:
            sub = stripe.Subscription.retrieve(sub_id)
        except Exception as exc:
            raise HTTPException(
                503, "Failed to retrieve subscription from Stripe"
            ) from exc
        sub_status = sub.get("status")
        if sub_status not in ("active", "trialing"):
            raise HTTPException(
                409,
                f"Subscription is not active (status={sub_status})",
            )
        effective_status = sub_status
        ts = sub.get("current_period_end")
        if ts:
            period_end = datetime.fromtimestamp(float(ts), tz=timezone.utc)
    else:
        if session.get("mode") == "subscription":
            raise HTTPException(
                400, "Subscription missing from subscription checkout session"
            )
        if session.get("refunded") is True:
            raise HTTPException(400, "Checkout payment has been refunded")
        payment_intent = session.get("payment_intent")
        if isinstance(payment_intent, str) and payment_intent:
            try:
                pi = stripe.PaymentIntent.retrieve(
                    payment_intent, expand=["latest_charge"]
                )
            except Exception as exc:
                raise HTTPException(
                    503, "Failed to verify payment status with Stripe"
                ) from exc
            if _is_payment_intent_refunded(pi):
                raise HTTPException(400, "Checkout payment has been refunded")
        elif isinstance(payment_intent, dict) and _is_payment_intent_refunded(
            payment_intent
        ):
            raise HTTPException(400, "Checkout payment has been refunded")

        days = TIER_PERIOD_DAYS.get(tier or "", 3)
        created_ts = session.get("created")
        if created_ts is not None:
            created_dt = datetime.fromtimestamp(
                float(created_ts), tz=timezone.utc
            )
            period_end = created_dt + timedelta(days=days)
            if datetime.now(timezone.utc) > period_end:
                raise HTTPException(
                    400, "Trial checkout session is outside its valid period"
                )
        elif tier == "trial":
            period_end = datetime.now(timezone.utc) + timedelta(days=days)

    # Atomically claim this checkout session_id and update the Account row.
    with public_session_scope() as db:
        try:
            db.add(
                StripeEvent(
                    stripe_event_id=session_claim_id,
                    status=STATUS_PROCESSED,
                    claimed_at=datetime.now(timezone.utc),
                )
            )
            db.flush()
        except IntegrityError as exc:
            raise HTTPException(
                409, "Checkout session has already been verified"
            ) from exc

        row = db.query(Account).filter(
            Account.id == account_id,
        ).first()
        if row is None:
            raise HTTPException(404, "Account not found")
        row.stripe_subscription_tier = tier
        row.stripe_subscription_status = effective_status
        if sub_id:
            row.stripe_subscription_id = sub_id
        if period_end is not None:
            row.stripe_current_period_end = period_end
        if tier and tier != "trial":
            row.trial_used = True
        db.add(row)

    # setup_complete is deliberately NOT set here.  The client-side
    # wizard continues after payment through the profile-completion
    # steps (avatar, banner, status, kaomoji, verify-email) and calls
    # the settings API to mark setup_complete on the final step.

    return StatusResponse(
        tier=tier,
        status=effective_status,
        current_period_end=period_end.isoformat() if period_end else None,
    )


@router.post("/change-plan")
@limiter.limit("10/hour")
async def change_plan(
    request: Request,
    body: ChangePlanRequest,
    account_id: int = Depends(require_auth),
) -> ChangePlanResponse:
    """Change the subscription tier for the authenticated user.

    Validation rules (enforced server-side; client checks are UX-only):
      1. Destination tier must differ from current tier.
      2. Cannot switch TO trial from any paid tier (or if trial_used).
      3. Cannot switch FROM trial — trial users must use /checkout.
      4. Subscription status must be active (or trialing).
      5. 24-hour cooldown between tier changes (last_tier_change_at).
      6. Destination price env var must be configured.
    """
    _init_stripe()

    if body.tier not in _TIER_PRICE_IDS:
        raise HTTPException(400, f"Unknown tier: {body.tier}")

    with public_session_scope() as session:
        row = session.query(Account).filter(
            Account.id == account_id
        ).first()
        if row is None:
            raise HTTPException(404, "Account not found")

        current_tier = row.stripe_subscription_tier
        subscription_status = row.stripe_subscription_status
        subscription_id = row.stripe_subscription_id
        last_change = row.last_tier_change_at
        trial_used = row.trial_used or False

        # Rule 1: same-tier no-op
        if body.tier == current_tier:
            raise HTTPException(
                400, f"Account is already on the {current_tier} tier",
            )

        # Rule 2: cannot switch TO trial
        if body.tier == "trial":
            if trial_used:
                raise HTTPException(
                    400,
                    "Trial is not available — this account has "
                    "already held a paid subscription",
                )
            if current_tier is not None and current_tier != "trial":
                raise HTTPException(
                    400,
                    "Cannot switch to trial from a paid tier",
                )

        # Rule 3: current tier is trial — must use /checkout
        if current_tier == "trial":
            raise HTTPException(
                400,
                "Trial users cannot use this endpoint. "
                "Use /checkout to upgrade to a paid tier.",
            )

        # Rule 4: subscription not active
        if subscription_status not in ("active", "trialing"):
            raise HTTPException(
                409,
                f"Subscription status is '{subscription_status}'. "
                "Only active subscriptions can change tier.",
            )

        # Rule 5: 24-hour cooldown
        if last_change is not None:
            from datetime import timedelta

            elapsed = datetime.now(timezone.utc) - last_change
            if elapsed < timedelta(hours=24):
                retry_at = last_change + timedelta(hours=24)
                raise HTTPException(
                    429,
                    detail=(
                        f"Tier change cooldown active. "
                        f"Retry after {retry_at.isoformat()}"
                    ),
                    headers={"Retry-After": str(int(
                        (retry_at - datetime.now(timezone.utc)
                         ).total_seconds())
                    )},
                )

        # Rule 6: price env var must be configured
        price_id = _TIER_PRICE_IDS[body.tier]
        if not price_id:
            raise HTTPException(
                503, f"{body.tier} price not configured",
            )

        # If we get here, the change is permitted.
        # Fetch the subscription to get the existing item id.
        try:
            sub = stripe.Subscription.retrieve(subscription_id)
        except Exception:
            import traceback
            traceback.print_exc()
            raise HTTPException(
                503,
                "Failed to retrieve subscription from Stripe. "
                "Please refresh and try again.",
            )

        items = sub.get("items", {}).get("data", [])
        if not items:
            raise HTTPException(
                503, "No subscription items found",
            )
        existing_item_id = items[0]["id"]

        # Swap the price on the existing subscription.
        try:
            stripe.Subscription.modify(
                subscription_id,
                items=[{
                    "id": existing_item_id,
                    "price": price_id,
                }],
                proration_behavior="create_prorations",
            )
        except Exception:
            import traceback
            traceback.print_exc()
            raise HTTPException(503, "Stripe subscription update failed")

        # Synchronously update the local Account row (rule 7 from plan:
        # don't wait for the webhook).
        now = datetime.now(timezone.utc)
        row.stripe_subscription_tier = body.tier
        row.last_tier_change_at = now
        if not trial_used and current_tier == "trial":
            # Redundant given rule 3 prevents trial→change-plan,
            # but belt-and-suspenders for any future code path.
            row.trial_used = True
        if not trial_used and body.tier != "trial":
            row.trial_used = True
        session.add(row)
        session.flush()
        # Re-read the updated period_end for the response.
        updated_period_end = (
            row.stripe_current_period_end.isoformat()
            if row.stripe_current_period_end
            else None
        )

    return ChangePlanResponse(
        tier=body.tier,
        status="active",
        current_period_end=updated_period_end,
    )



# ── Include sub-routers ──────────────────────────────────────────

from .stripe_routes_webhook import router as webhook_router

router.include_router(webhook_router)


class AdminRefundRequest(BaseModel):
    account_id: int
    amount_cents: int | None = None
    reason: str


class AdminRefundResponse(BaseModel):
    refund_id: str
    status: str


@router.post(
    "/admin/refund",
    summary="Issue a Stripe refund for an account (superuser only)",
    response_model=AdminRefundResponse,
)
@limiter.limit("60/minute")
async def admin_refund(
    request: Request,
    body: AdminRefundRequest,
    _admin_id: int = Depends(require_superuser),
) -> AdminRefundResponse:
    """Look up the account's most recent charge and issue a refund.

    The actual account-tier mutation happens in the
    ``charge.refunded`` webhook handler — this endpoint only
    initiates the refund in Stripe so that manual dashboard
    refunds and API-initiated refunds behave identically.
    """
    _init_stripe()

    with public_session_scope() as session:
        account = session.query(Account).filter(
            Account.id == body.account_id
        ).first()
        if account is None:
            raise HTTPException(404, "Account not found")
        customer_id = account.stripe_customer_id
        if not customer_id:
            raise HTTPException(400, "Account has no Stripe customer")

    charges = stripe.Charge.list(
        customer=customer_id,
        limit=1,
    )
    if not charges.data:
        raise HTTPException(404, "No charges found for this account")

    latest_charge = charges.data[0]
    refund_kwargs: dict = {
        "charge": latest_charge["id"],
        "reason": "requested_by_customer",
        "metadata": {
            "refunded_by_admin": str(_admin_id),
            "admin_reason": body.reason,
        },
    }
    if body.amount_cents is not None:
        refund_kwargs["amount"] = body.amount_cents

    try:
        refund = stripe.Refund.create(**refund_kwargs)
    except Exception:
        logging.getLogger(__name__).exception(
            "Stripe refund failed for account %s", body.account_id,
        )
        raise HTTPException(503, "Stripe refund failed")

    return AdminRefundResponse(
        refund_id=refund["id"],
        status=refund["status"],
    )


# ── Admin dispute list (superuser only) ───────────────────────────


class DisputeEntryOut(BaseModel):
    id: int
    stripe_dispute_id: str
    account_id: int | None = None
    amount: int | None = None
    reason: str | None = None
    status: str
    evidence_due_by: str | None = None
    created_at: str | None = None
    resolved_at: str | None = None
    outcome: str | None = None

    model_config = {"from_attributes": True}


class DisputeListResponse(BaseModel):
    disputes: list[DisputeEntryOut]
    total: int
    open_count: int


@router.get(
    "/admin/disputes",
    summary="List Stripe disputes (superuser only)",
    response_model=DisputeListResponse,
)
@limiter.limit("60/minute")
async def admin_list_disputes(
    request: Request,
    _admin_id: int = Depends(require_superuser),
) -> DisputeListResponse:
    """Return all recorded disputes with evidence deadlines."""
    from extensions.auth.server.stripe_dispute import (
        StripeDispute,
    )

    with public_session_scope() as session:
        from sqlalchemy import desc, nullslast

        rows = (
            session.query(StripeDispute)
            .order_by(nullslast(desc(StripeDispute.created_at)))
            .all()
        )
        disputes: list[DisputeEntryOut] = []
        open_count = 0
        for r in rows:
            if r.status not in ("won", "lost"):
                open_count += 1
            disputes.append(DisputeEntryOut(
                id=r.id,
                stripe_dispute_id=r.stripe_dispute_id,
                account_id=r.account_id,
                amount=r.amount,
                reason=r.reason,
                status=r.status,
                evidence_due_by=(
                    r.evidence_due_by.isoformat()
                    if r.evidence_due_by else None
                ),
                created_at=(
                    r.created_at.isoformat() if r.created_at else None
                ),
                resolved_at=(
                    r.resolved_at.isoformat()
                    if r.resolved_at else None
                ),
                outcome=r.outcome,
            ))
        session.expunge_all()

    return DisputeListResponse(
        disputes=disputes,
        total=len(disputes),
        open_count=open_count,
    )
