"""Billing provider interface and the framework's unlimited default.

``quota_service`` used to import Stripe's tier tables straight out of
the auth extension, which meant a self-hosted install could not run
without Stripe's pricing baked in, and could not substitute its own
billing without editing the quota code.

The interface is tier-cap shaped rather than "ask the provider whether
this account is over quota". Counting turns is the framework's job and
is identical for every deployment; what differs is only *what the caps
are* and *whether an account without a subscription may chat at all*.
Keeping the counting here means a provider implementation cannot
accidentally change how usage is measured.

Resolution order:

1. a provider installed with :func:`set_billing_provider` — what an
   extension that owns billing does during extension load;
2. the dotted module path in the ``BILLING_PROVIDER`` setting, for a
   self-hoster who drops in an implementation without forking the
   quota code (see :mod:`airunner_engine.billing.registry`);
3. :class:`UnlimitedBillingProvider` — the open-source default, where
   a self-hosted install has no tiers and no caps.

The default is built lazily, on first resolution, so that a
deployment which never touches billing pays nothing for this module.
"""

from __future__ import annotations

import logging
from typing import Protocol, runtime_checkable

from airunner_engine.billing.registry import resolve_configured_provider

logger = logging.getLogger(__name__)


@runtime_checkable
class BillingProvider(Protocol):
    """What a deployment's billing has to answer about a tier.

    ``None`` from a cap method means "no limit". A tier the provider
    does not recognise should return ``0``, which callers treat as a
    zero allowance rather than as unlimited — the distinction matters,
    because conflating them turns an unknown tier into free access.
    """

    def requires_subscription(self) -> bool:
        """Whether an account with no tier is denied full access.

        A tierless account on a requiring provider may still chat
        within the provider's free allowance, if it grants one —
        only all-zero free caps mean no access at all.
        """
        ...

    def turns_cap(self, tier: str | None) -> int | None:
        """Turns allowed per billing period for *tier*."""
        ...

    def daily_turns_cap(self, tier: str | None) -> int | None:
        """Turns allowed per day for *tier*."""
        ...

    def daily_token_cap(self, tier: str | None) -> int | None:
        """Tokens allowed per day for *tier*."""
        ...

    def period_days(self, tier: str | None) -> int:
        """Length of *tier*'s billing period, in days."""
        ...


class UnlimitedBillingProvider:
    """No tiers, no caps — the default for a self-hosted install.

    Every cap is ``None`` and no subscription is required, so a fresh
    account can chat immediately with no billing extension present.
    """

    def requires_subscription(self) -> bool:
        """Return ``False`` — an account needs no tier to chat."""
        return False

    def turns_cap(self, tier: str | None) -> int | None:
        """Return ``None`` — unlimited turns per period."""
        return None

    def daily_turns_cap(self, tier: str | None) -> int | None:
        """Return ``None`` — unlimited turns per day."""
        return None

    def daily_token_cap(self, tier: str | None) -> int | None:
        """Return ``None`` — unlimited tokens per day."""
        return None

    def period_days(self, tier: str | None) -> int:
        """Return a nominal 30-day period, used only for date maths."""
        return 30


_provider: BillingProvider | None = None


def set_billing_provider(provider: BillingProvider) -> None:
    """Install *provider* as the deployment's billing authority.

    Called by the extension that owns billing, during extension load.
    Replacing an already-installed provider is logged, since two
    extensions both claiming billing is a configuration error that
    would otherwise be silent.
    """
    global _provider
    if _provider is not None and not isinstance(
        _provider, UnlimitedBillingProvider
    ):
        logger.warning(
            "Billing provider replaced: %s -> %s",
            type(_provider).__name__,
            type(provider).__name__,
        )
    _provider = provider
    logger.info("Billing provider: %s", type(provider).__name__)


def get_billing_provider() -> BillingProvider:
    """Return the active provider, resolving it on first call.

    An explicitly installed provider always wins.  With none
    installed, the ``BILLING_PROVIDER`` setting is consulted once and
    the result cached; otherwise the unlimited default applies.
    """
    global _provider
    if _provider is None:
        _provider = (
            resolve_configured_provider() or UnlimitedBillingProvider()
        )
    return _provider


def reset_billing_provider() -> None:
    """Drop any installed provider so the default is rebuilt."""
    global _provider
    _provider = None


__all__ = [
    "BillingProvider",
    "UnlimitedBillingProvider",
    "get_billing_provider",
    "set_billing_provider",
    "reset_billing_provider",
]
