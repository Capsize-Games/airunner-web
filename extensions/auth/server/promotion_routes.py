"""Promotion code admin + public API routes.

Endpoints:
  POST   /admin/promotions          — create a code (superuser)
  GET    /admin/promotions          — list all codes (superuser)
  GET    /admin/promotions/{id}/redemptions — redemptions log (superuser)
  PATCH  /admin/promotions/{id}     — toggle is_active (superuser)
  POST   /redeem                    — redeem a code (authenticated)
"""

from __future__ import annotations

import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from airunner_engine.database.session import public_session_scope
from extensions.auth.server.dependencies import (
    require_auth,
    require_superuser,
)
from extensions.auth.server.limiter import limiter
from extensions.auth.server.models import Account
from extensions.auth.server.promotion_code import PromotionCode
from extensions.auth.server.user_promotion import UserPromotion
from extensions.auth.server.promo_service import (
    PromoError,
    create_promotion,
    redeem_code,
    revoke_promotion,
)

logger = logging.getLogger("airunner.auth.promotions")
router = APIRouter()


# ── Request / Response schemas ────────────────────────────────────


class CreatePromotionRequest(BaseModel):
    label: Optional[str] = None
    tier: Optional[str] = None
    percent_off: int
    duration_days: Optional[int] = None
    max_redemptions: Optional[int] = None
    expires_at: Optional[str] = None


class PromotionResponse(BaseModel):
    id: int
    code: str
    label: Optional[str]
    tier: Optional[str]
    percent_off: int
    duration_days: Optional[int]
    max_redemptions: Optional[int]
    redemption_count: int
    is_active: bool
    expires_at: Optional[str]
    stripe_promotion_code_id: Optional[str]
    created_at: Optional[str]

    @classmethod
    def from_orm(cls, p: PromotionCode) -> "PromotionResponse":
        return cls(
            id=p.id,
            code=p.code or "",
            label=p.label,
            tier=p.tier,
            percent_off=int(p.percent_off),
            duration_days=p.duration_days,
            max_redemptions=p.max_redemptions,
            redemption_count=int(p.redemption_count),
            is_active=bool(p.is_active),
            expires_at=(
                p.expires_at.isoformat() if p.expires_at else None
            ),
            stripe_promotion_code_id=p.stripe_promotion_code_id,
            created_at=(
                p.created_at.isoformat() if p.created_at else None
            ),
        )


class PromotionListResponse(BaseModel):
    promotions: list[PromotionResponse]


class UserPromotionResponse(BaseModel):
    id: int
    promotion_id: int
    account_id: int
    email: Optional[str]
    username: Optional[str]
    tier_granted: Optional[str]
    percent_off_granted: int
    grant_expires_at: Optional[str]
    redeemed_at: Optional[str]


class RedemptionListResponse(BaseModel):
    redemptions: list[UserPromotionResponse]


class ToggleActiveRequest(BaseModel):
    is_active: bool


class RedeemRequest(BaseModel):
    code: str


class RedeemResponse(BaseModel):
    message: str
    tier: Optional[str]
    grant_expires_at: Optional[str]


# ── Admin endpoints ────────────────────────────────────────────────


@router.post(
    "/admin/promotions",
    summary="Create a new promotion code",
)
@limiter.limit("60/minute")
async def admin_create_promotion(
    request: Request,
    body: CreatePromotionRequest,
    account_id: int = Depends(require_superuser),
) -> PromotionResponse:
    """Create a code and return it with the plaintext value.

    This is the only endpoint where the plaintext code is returned.
    """
    try:
        expires = None
        if body.expires_at:
            from datetime import datetime, timezone
            expires = datetime.fromisoformat(body.expires_at)
            if expires.tzinfo is None:
                expires = expires.replace(tzinfo=timezone.utc)
        promo = create_promotion(
            tier=body.tier,
            percent_off=body.percent_off,
            duration_days=body.duration_days,
            max_redemptions=body.max_redemptions,
            expires_at=expires,
            label=body.label,
            created_by_account_id=account_id,
        )
    except PromoError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return PromotionResponse.from_orm(promo)


@router.get(
    "/admin/promotions",
    summary="List all promotion codes",
)
@limiter.limit("60/minute")
async def admin_list_promotions(
    request: Request,
    account_id: int = Depends(require_superuser),
) -> PromotionListResponse:
    """List all codes with redemption counts and status."""
    with public_session_scope() as session:
        rows = (
            session.query(PromotionCode)
            .order_by(PromotionCode.created_at.desc())
            .all()
        )
        return PromotionListResponse(
            promotions=[PromotionResponse.from_orm(r) for r in rows]
        )


@router.get(
    "/admin/promotions/{promotion_id}/redemptions",
    summary="List redemptions for a promotion code",
)
@limiter.limit("60/minute")
async def admin_list_redemptions(
    request: Request,
    promotion_id: int,
    account_id: int = Depends(require_superuser),
) -> RedemptionListResponse:
    """Return every account that redeemed this code."""
    with public_session_scope() as session:
        rows = (
            session.query(
                UserPromotion, Account.email, Account.username
            )
            .join(Account, UserPromotion.account_id == Account.id)
            .filter(UserPromotion.promotion_id == promotion_id)
            .order_by(UserPromotion.redeemed_at.desc())
            .all()
        )
        result: list[UserPromotionResponse] = []
        for up, email, username in rows:
            result.append(
                UserPromotionResponse(
                    id=up.id,
                    promotion_id=up.promotion_id,
                    account_id=up.account_id,
                    email=email,
                    username=username,
                    tier_granted=up.tier_granted,
                    percent_off_granted=int(up.percent_off_granted),
                    grant_expires_at=(
                        up.grant_expires_at.isoformat()
                        if up.grant_expires_at
                        else None
                    ),
                    redeemed_at=(
                        up.redeemed_at.isoformat()
                        if up.redeemed_at
                        else None
                    ),
                )
            )
        return RedemptionListResponse(redemptions=result)


@router.patch(
    "/admin/promotions/{promotion_id}",
    summary="Activate or deactivate a promotion code",
)
@limiter.limit("60/minute")
async def admin_toggle_promotion(
    request: Request,
    promotion_id: int,
    body: ToggleActiveRequest,
    account_id: int = Depends(require_superuser),
) -> dict:
    """Toggle the is_active flag — does not affect existing grants."""
    if not body.is_active:
        try:
            revoke_promotion(promotion_id)
        except PromoError as exc:
            raise HTTPException(
                status_code=404, detail=str(exc)
            ) from exc
        return {"status": "deactivated"}
    # Re-activation: flip the flag back.
    with public_session_scope() as session:
        promo = session.get(PromotionCode, promotion_id)
        if promo is None:
            raise HTTPException(
                status_code=404, detail="Promotion code not found"
            )
        promo.is_active = True
        session.add(promo)
    return {"status": "activated"}


# ── Public / authenticated endpoint ────────────────────────────────


@router.post(
    "/redeem",
    summary="Redeem a promotion code",
)
@limiter.limit("5/minute")
async def redeem_promotion(
    request: Request,
    body: RedeemRequest,
    account_id: int = Depends(require_auth),
) -> RedeemResponse:
    """Validate and redeem a code for the authenticated user."""
    try:
        user_promo = redeem_code(body.code, account_id)
    except PromoError as exc:
        msg = str(exc)
        if "already redeemed" in msg.lower():
            raise HTTPException(status_code=409, detail=msg) from exc
        if (
            "expired" in msg.lower()
            or "limit" in msg.lower()
            or "no longer active" in msg.lower()
        ):
            raise HTTPException(status_code=410, detail=msg) from exc
        raise HTTPException(status_code=404, detail=msg) from exc

    return RedeemResponse(
        message="Promotion code redeemed successfully",
        tier=user_promo.tier_granted,
        grant_expires_at=(
            user_promo.grant_expires_at.isoformat()
            if user_promo.grant_expires_at
            else None
        ),
    )
