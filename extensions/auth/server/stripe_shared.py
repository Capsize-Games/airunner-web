"""Shared Stripe helpers used by both stripe_routes and webhook.

Extracted from ``stripe_routes.py`` to eliminate the circular
import between ``stripe_routes`` → ``stripe_routes_webhook`` →
``stripe_routes`` that was held together by load-order-dependent
module-top imports.
"""

from __future__ import annotations

from fastapi import HTTPException

from airunner_engine.database.session import public_session_scope
from extensions.auth.server.models import Account

# Number of billing-period days per tier. Read through
# StripeBillingProvider by deployments that consult billing.
TIER_PERIOD_DAYS: dict[str, int] = {
    "trial": 3,
}


def load_account_billing(
    account_id: int,
) -> tuple[str | None, str, str]:
    """Return (stripe_customer_id, email, username) for *account_id*."""
    with public_session_scope() as session:
        row = session.query(Account).filter(
            Account.id == account_id,
        ).first()
        if row is None:
            raise HTTPException(404, "Account not found")
        return row.stripe_customer_id, row.email, row.username


def save_customer_id(account_id: int, customer_id: str) -> None:
    """Persist *customer_id* on the account row."""
    with public_session_scope() as session:
        row = session.query(Account).filter(
            Account.id == account_id,
        ).first()
        if row:
            row.stripe_customer_id = customer_id
            session.add(row)


def tier_from_price(price_id: str, price_map: dict[str, str]) -> str | None:
    """Map a Stripe price ID to a tier slug."""
    return next(
        (k for k, v in price_map.items() if v and v == price_id),
        None,
    )


__all__ = [
    "TIER_PERIOD_DAYS",
    "load_account_billing",
    "save_customer_id",
    "tier_from_price",
]
