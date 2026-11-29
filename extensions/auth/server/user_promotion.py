"""User promotion join/audit model — public schema."""

from __future__ import annotations

import datetime

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)

from airunner_engine.database.base import BaseModel


class UserPromotion(BaseModel):
    """One row per successful redemption — join table + audit record.

    Snapshots the grant at redemption time so later edits to the
    PromotionCode row cannot retroactively change entitlements for
    accounts that already redeemed it.
    """

    __tablename__ = "user_promotions"
    __public_schema__ = True

    id = Column(Integer, primary_key=True, autoincrement=True)

    promotion_id = Column(
        Integer, ForeignKey("promotion_codes.id"),
        nullable=False, index=True,
    )

    account_id = Column(
        Integer, ForeignKey("accounts.id"),
        nullable=False, index=True,
    )

    redeemed_at = Column(
        DateTime,
        default=lambda: datetime.datetime.now(datetime.timezone.utc),
    )

    tier_granted = Column(String, nullable=True)

    percent_off_granted = Column(Integer, nullable=False)

    grant_expires_at = Column(DateTime, nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "promotion_id", "account_id",
            name="uq_user_promotions_promo_account",
        ),
    )


__all__ = ["UserPromotion"]
