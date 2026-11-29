"""Stripe webhook routes — webhook receiver and event dispatch.

Endpoints:
  POST /webhook  — Stripe webhook receiver (sig-verified, no auth)

All event dispatch handlers (_handle_checkout_completed, etc.) live here
because they are only called by the webhook handler.  Shared helpers
(_load_account_billing, _tier_from_price, _save_customer_id) are
imported from the parent stripe_routes module.
"""

from __future__ import annotations

import hashlib
import logging
import os
from datetime import datetime, timezone
from typing import Any

import stripe
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from airunner_engine.database.session import public_session_scope
from extensions.auth.server.models import Account
from extensions.auth.server.stripe_event_dedup import (
    claim_event,
    mark_failed,
    mark_processed,
)

# Import shared helpers from the shared module (eliminates the
# circular import stripe_routes → webhook → stripe_routes).
from .stripe_shared import (
    load_account_billing as _load_account_billing,
    save_customer_id as _save_customer_id,
    tier_from_price as _tier_from_price,
    TIER_PERIOD_DAYS,
)

logger = logging.getLogger(__name__)

router = APIRouter()

# nosemgrep: missing-auth-dependency (Stripe signature-verified)
@router.post("/webhook")
async def stripe_webhook(request: Request) -> dict:
    """Receive and process Stripe webhook events."""
    payload = await request.body()
    sig = request.headers.get("stripe-signature", "")
    secret = os.getenv("STRIPE_WEBHOOK_SECRET", "")
    # Fail closed: an empty secret means HMAC(key=b"", msg) which is
    # trivially forgeable by anyone.  Reject before construct_event.
    if not secret:
        raise HTTPException(
            500,
            "Server misconfiguration — webhook secret is not set.  "
            "Set STRIPE_WEBHOOK_SECRET in the environment.",
        )
    try:
        event = stripe.Webhook.construct_event(payload, sig, secret)
    except Exception:
        raise HTTPException(400, "Invalid webhook signature")
    # The claim row is only confirmed once dispatch returns, so a failed
    # dispatch leaves the event re-dispatchable on Stripe's next retry
    # instead of being answered "already_processed" forever.
    if not claim_event(event["id"]):
        return {"status": "already_processed"}
    try:
        _dispatch_event(event)
    except Exception:
        mark_failed(event["id"])
        raise
    mark_processed(event["id"])
    return {"status": "ok"}


# ── Event dispatching ───────────────────────────────────────────────────


def _dispatch_event(event: dict) -> None:
    etype = event.get("type", "")
    obj = event["data"]["object"]
    if etype == "checkout.session.completed":
        _handle_checkout_completed(obj)
    elif etype in (
        "customer.subscription.created",
        "customer.subscription.updated",
    ):
        _handle_subscription_updated(obj)
    elif etype == "customer.subscription.deleted":
        _handle_subscription_deleted(obj)
    elif etype == "charge.refunded":
        _handle_charge_refunded(obj)
    elif etype == "charge.dispute.created":
        _handle_dispute_created(obj)
    elif etype == "charge.dispute.closed":
        _handle_dispute_closed(obj)


def _handle_checkout_completed(session_obj: dict) -> None:
    metadata = session_obj.get("metadata", {})
    account_id = int(metadata.get("account_id", 0) or 0)
    promo_code = metadata.get("promo_code", "").strip()

    tier = metadata.get("tier")
    sub_id = session_obj.get("subscription")
    if not account_id:
        return

    from datetime import timedelta

    # Payment mode (one-time, e.g. trial) — no subscription object.
    # Set a synthetic period end based on the tier's billing days so
    # quota tracking works without a real Stripe subscription.
    if sub_id is None:
        days = TIER_PERIOD_DAYS.get(tier or "", 3)
        period_end = datetime.now(timezone.utc) + timedelta(days=days)
        with public_session_scope() as session:
            row = session.query(Account).filter(
                Account.id == account_id,
            ).first()
            if row:
                row.stripe_subscription_tier = tier
                row.stripe_subscription_status = "active"
                row.stripe_current_period_end = period_end
                session.add(row)
        _record_promo_redemption(promo_code, account_id)
        return

    # Subscription mode — real Stripe subscription.
    with public_session_scope() as session:
        row = session.query(Account).filter(
            Account.id == account_id
        ).first()
        if row:
            row.stripe_subscription_id = sub_id
            row.stripe_subscription_tier = tier
            row.stripe_subscription_status = "active"
            if tier and tier != "trial":
                row.trial_used = True
            session.add(row)

    _record_promo_redemption(promo_code, account_id)


def _record_promo_redemption(
    promo_code: str, account_id: int,
) -> None:
    """Create a UserPromotion row for a discount code used at checkout.

    Only the audit row is written — the webhook already set the Account
    billing fields.  Errors are logged but never raised, since the
    checkout already completed successfully.
    """
    if not promo_code:
        return
    try:
        from extensions.auth.server.promo_service import (
            redeem_code as _redeem_discount,
        )
        _redeem_discount(promo_code, account_id)
    except Exception:
        logger = logging.getLogger(__name__)
        # The code itself is a redeemable entitlement, so it is
        # fingerprinted rather than logged: enough to correlate this
        # failure with a specific code during triage, not enough to
        # replay one out of log storage.
        logger.exception(
            "Failed to record promo redemption for account %d "
            "with code %s after successful checkout",
            account_id,
            _promo_fingerprint(promo_code),
        )


def _promo_fingerprint(promo_code: str) -> str:
    """Return a short, non-reversible identifier for *promo_code*."""
    digest = hashlib.sha256(promo_code.encode("utf-8")).hexdigest()
    return f"sha256:{digest[:12]}"


def _handle_subscription_updated(sub: dict) -> None:
    customer_id = sub.get("customer")
    if not customer_id:
        return
    ts = sub.get("current_period_end")
    period_end = (
        datetime.fromtimestamp(ts, tz=timezone.utc) if ts else None
    )
    items = sub.get("items", {}).get("data", [])
    price_id = items[0]["price"]["id"] if items else None
    tier = _tier_from_price(price_id) if price_id else None
    with public_session_scope() as session:
        row = session.query(Account).filter(
            Account.stripe_customer_id == customer_id
        ).first()
        if row:
            row.stripe_subscription_status = sub.get("status")
            row.stripe_subscription_id = sub.get("id")
            row.stripe_current_period_end = period_end
            if tier:
                row.stripe_subscription_tier = tier
            session.add(row)


def _handle_subscription_deleted(sub: dict) -> None:
    customer_id = sub.get("customer")
    if not customer_id:
        return
    with public_session_scope() as session:
        row = session.query(Account).filter(
            Account.stripe_customer_id == customer_id
        ).first()
        if row:
            row.stripe_subscription_status = "canceled"
            row.stripe_subscription_tier = None
            row.stripe_current_period_end = None
            session.add(row)


# ── Refund / dispute webhook handlers ────────────────────────────────────


def _handle_charge_refunded(charge: dict) -> None:
    """Revoke subscription/trial access when a charge is refunded.

    Sets status to ``"refunded"``, clears tier and period_end
    (mirrors ``_handle_subscription_deleted``).
    """
    customer_id = charge.get("customer")
    if not customer_id:
        return

    with public_session_scope() as session:
        row = session.query(Account).filter(
            Account.stripe_customer_id == customer_id
        ).first()
        if row is None:
            return

        row.stripe_subscription_status = "refunded"
        row.stripe_subscription_tier = None
        row.stripe_current_period_end = None
        session.add(row)


def _handle_dispute_created(dispute: dict) -> None:
    """Log a chargeback dispute, suspend the account, and record the
    dispute row so the admin can track evidence deadlines.

    On the second dispute against the same account, also sets
    ``is_banned`` permanently (repeat-offender escalation).
    """
    import logging

    logger = logging.getLogger(__name__)
    charge_id = str(dispute.get("charge", ""))
    dispute_id = str(dispute.get("id", ""))
    customer_id: str | None = None

    # Resolve customer_id from the associated charge.
    if charge_id:
        try:
            ch = stripe.Charge.retrieve(charge_id)
            customer_id = ch.get("customer")
        except Exception:
            logger.warning(
                "Failed to retrieve Charge %s for dispute attribution "
                "— proceeding without customer_id",
                charge_id,
            )

    with public_session_scope() as session:
        row = None
        if customer_id:
            row = session.query(Account).filter(
                Account.stripe_customer_id == customer_id
            ).first()

        account_id = row.id if row else None
        amount = dispute.get("amount")
        reason = dispute.get("reason", "unknown")
        evidence_due = dispute.get("evidence_details", {}).get("due_by")
        evidence_due_by: datetime | None = None
        if evidence_due:
            try:
                evidence_due_by = datetime.fromtimestamp(
                    int(evidence_due), tz=timezone.utc,
                )
            except (TypeError, ValueError, OSError):
                pass

        logger.warning(
            "charge.dispute.created — account_id=%s amount=%s reason=%s",
            account_id,
            amount,
            reason,
        )

        if row:
            row.is_suspended = True
            session.add(row)

        # Record the dispute row.
        from extensions.auth.server.stripe_dispute import (
            StripeDispute,
        )
        session.add(StripeDispute(
            stripe_dispute_id=dispute_id,
            account_id=account_id,
            amount=amount,
            reason=str(reason),
            status=str(dispute.get("status", "needs_response")),
            evidence_due_by=evidence_due_by,
            created_at=datetime.now(timezone.utc),
        ))

        # ── Repeat-offender escalation ─────────────────────────
        if account_id is not None:
            prior_count = (
                session.query(StripeDispute)
                .filter(
                    StripeDispute.account_id == account_id,
                    StripeDispute.stripe_dispute_id != dispute_id,
                )
                .count()
            )
            if prior_count >= 1:
                if row:
                    row.is_banned = True
                    row.ban_reason = "repeat_chargeback"
                    session.add(row)
                logger.warning(
                    "Repeat-offender banned: account_id=%s "
                    "(dispute #%d)",
                    account_id,
                    prior_count + 1,
                )


def _handle_dispute_closed(dispute: dict) -> None:
    """Record the resolution of a dispute (won or lost)."""
    import logging

    logger = logging.getLogger(__name__)
    dispute_id = str(dispute.get("id", ""))
    status = str(dispute.get("status", ""))

    with public_session_scope() as session:
        from extensions.auth.server.stripe_dispute import (
            StripeDispute,
        )
        row = (
            session.query(StripeDispute)
            .filter(StripeDispute.stripe_dispute_id == dispute_id)
            .first()
        )
        if row is None:
            logger.warning(
                "charge.dispute.closed for unknown dispute %s",
                dispute_id,
            )
            return
        row.status = status
        row.resolved_at = datetime.now(timezone.utc)
        if status == "won":
            row.outcome = "won"
        elif status == "lost":
            row.outcome = "lost"
        session.add(row)

    logger.info(
        "charge.dispute.closed — dispute_id=%s status=%s",
        dispute_id,
        status,
    )


# ── Admin-initiated refund endpoint ──────────────────────────────────────

