"""Stripe webhook event deduplication log (public schema)."""

from __future__ import annotations

import datetime

from sqlalchemy import Column, DateTime, Integer, String

from airunner_engine.database.base import BaseModel

#: A delivery has claimed this event and dispatch is in flight.
STATUS_PENDING = "pending"
#: Dispatch completed successfully — never dispatch this event again.
STATUS_PROCESSED = "processed"
#: Dispatch raised — a later Stripe retry is allowed to re-dispatch.
STATUS_FAILED = "failed"


def _utcnow() -> datetime.datetime:
    """Return the current UTC time."""
    return datetime.datetime.now(datetime.timezone.utc)


class StripeEvent(BaseModel):
    """One row per Stripe webhook delivery, with its dispatch outcome.

    The row is a *claim*, not a receipt: it is written as ``pending``
    before dispatch and only moves to ``processed`` once dispatch has
    actually succeeded.  A delivery whose dispatch raised is left
    ``failed`` so Stripe's automatic retry re-runs it, instead of being
    answered ``already_processed`` and silently dropped.
    """

    __tablename__ = "stripe_events"
    __public_schema__ = True

    id = Column(Integer, primary_key=True, autoincrement=True)
    stripe_event_id = Column(
        String, unique=True, nullable=False, index=True
    )
    status = Column(
        String(length=16), nullable=False, default=STATUS_PENDING
    )
    claimed_at = Column(DateTime, default=_utcnow)
    created_at = Column(DateTime, default=_utcnow)


__all__ = [
    "StripeEvent",
    "STATUS_PENDING",
    "STATUS_PROCESSED",
    "STATUS_FAILED",
]
