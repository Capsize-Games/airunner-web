"""Stripe dispute record — public schema, cross-tenant audit trail.

Each row mirrors one Stripe dispute so the admin has a local
checklist of evidence deadlines without relying solely on Stripe's
email reminders.
"""

from __future__ import annotations

import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from airunner_engine.database.base import BaseModel


class StripeDispute(BaseModel):
    """One row per Stripe chargeback / dispute.

    Lives in the public schema so admins can query disputes without
    tenant context.
    """

    __tablename__ = "stripe_disputes"
    __public_schema__ = True

    id = Column(Integer, primary_key=True, autoincrement=True)
    stripe_dispute_id = Column(
        String, unique=True, nullable=False, index=True,
    )
    account_id = Column(
        Integer, ForeignKey("accounts.id"), nullable=True, index=True,
    )
    amount = Column(Integer, nullable=True)
    reason = Column(String, nullable=True)
    status = Column(String, nullable=False, default="needs_response")
    evidence_due_by = Column(DateTime, nullable=True)
    created_at = Column(
        DateTime,
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
    )
    resolved_at = Column(DateTime, nullable=True)
    outcome = Column(String, nullable=True)  # won | lost


__all__ = ["StripeDispute"]
