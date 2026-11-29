"""Stripe-backed billing provider for the hosted deployment.

Wraps the tier tables that already live in ``stripe_routes`` so a
deployment that consults billing can read them through
``airunner_engine.billing`` instead of importing this extension
directly. The UwUchat product no longer consults them.

Deliberately a thin adapter with no logic of its own: the tables stay
the single source of truth, so enabling this provider reproduces the
pre-interface behaviour exactly. When billing moves out to its own
extension (#211) this module moves with it and nothing else changes.

An unknown tier resolves to ``0`` rather than ``None``, because
``None`` means unlimited — reading an unrecognised tier as unlimited
would turn a typo, or a tier removed from the tables, into free access.
"""

from __future__ import annotations


class StripeBillingProvider:
    """Reads caps from the Stripe tier tables."""

    def requires_subscription(self) -> bool:
        """Return ``True`` — no tier means no active subscription."""
        return True

    def turns_cap(self, tier: str | None) -> int | None:
        """Return the per-period turn cap for *tier*."""
        from extensions.auth.server.stripe_routes import TIER_CAPS

        return TIER_CAPS.get(tier or "", 0)

    def daily_turns_cap(self, tier: str | None) -> int | None:
        """Return the per-day turn cap for *tier*."""
        from extensions.auth.server.stripe_routes import TIER_DAILY_CAPS

        return TIER_DAILY_CAPS.get(tier or "", 0)

    def daily_token_cap(self, tier: str | None) -> int | None:
        """Return the per-day token cap for *tier*."""
        from extensions.auth.server.stripe_routes import (
            TIER_DAILY_TOKEN_CAPS,
        )

        return TIER_DAILY_TOKEN_CAPS.get(tier or "", 0)

    def period_days(self, tier: str | None) -> int:
        """Return the billing-period length in days for *tier*."""
        from extensions.auth.server.stripe_routes import TIER_PERIOD_DAYS

        return TIER_PERIOD_DAYS.get(tier or "", 30)


def stripe_is_configured() -> bool:
    """Return whether this deployment actually has Stripe set up."""
    import os

    return bool((os.environ.get("STRIPE_API_KEY") or "").strip())


def register() -> None:
    """Claim billing for this deployment, if Stripe is configured.

    Registration is conditional because the auth extension is not
    optional the way billing is: a self-hosted install needs it for
    accounts at all.  Claiming billing unconditionally would mean
    ``requires_subscription()`` is true on every self-hosted install,
    and since nobody there has a Stripe tier, every account would be
    permanently over quota — the product would be locked shut by the
    extension that exists to let people in.

    With no ``STRIPE_API_KEY`` the framework's
    ``UnlimitedBillingProvider`` stays in place. A hosted deployment
    sets the key, so nothing changes there.
    """
    import logging

    from airunner_engine.billing import set_billing_provider

    logger = logging.getLogger(__name__)
    if not stripe_is_configured():
        logger.info(
            "STRIPE_API_KEY not set — leaving billing unlimited "
            "(self-hosted default)"
        )
        return
    set_billing_provider(StripeBillingProvider())


__all__ = ["StripeBillingProvider", "register", "stripe_is_configured"]
