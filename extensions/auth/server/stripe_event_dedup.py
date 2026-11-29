"""Claim/confirm bookkeeping for Stripe webhook delivery dedup.

Stripe redelivers webhooks aggressively — on network failure, on a 5xx
response, and whenever an operator clicks "resend".  Two properties have
to hold at once:

* A delivery whose dispatch **succeeded** must never be dispatched
  again (double entitlement grants, double refunds).
* A delivery whose dispatch **failed** must be dispatched again, or a
  paid subscription is silently never activated.

A single "seen this id" marker cannot express both, so each event gets a
claim row that starts ``pending`` and is confirmed ``processed`` only
after dispatch returns.  Concurrent duplicates race on the unique index
rather than on a check-then-insert, so the loser is answered
``already_processed`` instead of raising ``IntegrityError`` (HTTP 500).
"""

from __future__ import annotations

import datetime
import logging

from sqlalchemy.exc import IntegrityError

from airunner_engine.database.session import public_session_scope
from extensions.auth.server.stripe_event import (
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_PROCESSED,
    StripeEvent,
)

logger = logging.getLogger(__name__)

# How long a ``pending`` claim is honoured before another delivery may
# take it over.  A claim outlives its process only if that process died
# mid-dispatch; Stripe's retry schedule runs for hours, so a lease well
# above the request timeout still leaves plenty of retries to recover.
CLAIM_LEASE_SECONDS = 300


def _utcnow() -> datetime.datetime:
    """Return the current UTC time."""
    return datetime.datetime.now(datetime.timezone.utc)


def _is_stale(claimed_at: datetime.datetime | None) -> bool:
    """Return whether a ``pending`` claim may be taken over."""
    if claimed_at is None:
        return True
    if claimed_at.tzinfo is None:
        claimed_at = claimed_at.replace(tzinfo=datetime.timezone.utc)
    age = (_utcnow() - claimed_at).total_seconds()
    return age >= CLAIM_LEASE_SECONDS


def claim_event(event_id: str) -> bool:
    """Try to claim *event_id* for dispatch.

    Returns ``True`` when this caller owns the event and must dispatch
    it, ``False`` when the event is already processed or is in flight in
    another worker.  Callers that get ``True`` must follow up with
    :func:`mark_processed` or :func:`mark_failed`.
    """
    try:
        with public_session_scope() as session:
            session.add(
                StripeEvent(
                    stripe_event_id=event_id,
                    status=STATUS_PENDING,
                    claimed_at=_utcnow(),
                )
            )
        return True
    except IntegrityError:
        # A concurrent delivery, or an earlier one, already inserted the
        # claim row.  Fall through and inspect its outcome.
        return _reclaim_existing(event_id)


def _reclaim_existing(event_id: str) -> bool:
    """Decide whether an existing claim row may be re-dispatched."""
    with public_session_scope() as session:
        row = (
            session.query(StripeEvent)
            .filter(StripeEvent.stripe_event_id == event_id)
            .with_for_update()
            .first()
        )
        if row is None or row.status == STATUS_PROCESSED:
            return False
        if row.status == STATUS_PENDING and not _is_stale(row.claimed_at):
            return False
        # Failed, or a claim abandoned by a worker that died mid-dispatch.
        row.status = STATUS_PENDING
        row.claimed_at = _utcnow()
        session.add(row)
    logger.info("Re-dispatching Stripe event after an incomplete attempt")
    return True


def _set_status(event_id: str, status: str) -> None:
    """Move the claim row for *event_id* to *status*."""
    with public_session_scope() as session:
        row = (
            session.query(StripeEvent)
            .filter(StripeEvent.stripe_event_id == event_id)
            .first()
        )
        if row is None:
            return
        row.status = status
        session.add(row)


def mark_processed(event_id: str) -> None:
    """Record that dispatch for *event_id* completed successfully."""
    _set_status(event_id, STATUS_PROCESSED)


def mark_failed(event_id: str) -> None:
    """Record that dispatch for *event_id* raised, so retries re-run it."""
    _set_status(event_id, STATUS_FAILED)


__all__ = ["claim_event", "mark_processed", "mark_failed"]
