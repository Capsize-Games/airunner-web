"""Promotion code model — public schema, cross-tenant admin concept."""

from __future__ import annotations

import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
)

from airunner_engine.database.base import BaseModel


class PromotionCode(BaseModel):
    """A code that grants free or discounted access when redeemed.

    Lives in the public schema so admins can manage codes without tenant
    context.  Codes are generated server-side from an unambiguous
    alphabet — admin-chosen literals are never accepted.
    """

    __tablename__ = "promotion_codes"
    __public_schema__ = True

    id = Column(Integer, primary_key=True, autoincrement=True)

    code = Column(
        String, unique=True, nullable=False, index=True,
    )

    label = Column(String, nullable=True)

    tier = Column(String, nullable=True)

    percent_off = Column(Integer, nullable=False)

    duration_days = Column(Integer, nullable=True)

    max_redemptions = Column(Integer, nullable=True)

    redemption_count = Column(
        Integer, nullable=False, default=0,
    )

    is_active = Column(Boolean, nullable=False, default=True)

    expires_at = Column(DateTime, nullable=True)

    stripe_promotion_code_id = Column(String, nullable=True)

    created_by_account_id = Column(
        Integer, ForeignKey("accounts.id"), nullable=True,
    )
    created_at = Column(
        DateTime,
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
    )


__all__ = ["PromotionCode"]
