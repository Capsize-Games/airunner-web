"""Billing is pluggable, and the default lets a self-hosted install run.

quota_service used to import Stripe's tier tables straight out of the
auth extension, so a self-hosted UwUChat could not run without Stripe's
pricing baked in. Caps now come from a registered BillingProvider, with
UnlimitedBillingProvider as the framework default.

The framework interface and the Stripe adapter stay for deployments
that ship their own billing (see ``AGENTS.md``: do not remove
framework features). The UwUchat product no longer consults them —
under ``projects/uwuchat/LOCAL_ARCHITECTURE.md`` it is free local
software — so the pair that matters here is: the provider still
answers its tier tables verbatim, and the product ignores a
registered provider entirely.
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from airunner_engine.billing import (
    BillingProvider,
    UnlimitedBillingProvider,
    get_billing_provider,
    reset_billing_provider,
    set_billing_provider,
)
from extensions.auth.server.billing_provider import StripeBillingProvider


@pytest.fixture(autouse=True)
def _clean_registry():
    reset_billing_provider()
    yield
    reset_billing_provider()


class TestRegistry:
    """Resolution is explicit and defaults to unlimited."""

    def test_default_is_unlimited(self) -> None:
        assert isinstance(get_billing_provider(), UnlimitedBillingProvider)

    def test_registered_provider_wins(self) -> None:
        provider = StripeBillingProvider()
        set_billing_provider(provider)
        assert get_billing_provider() is provider

    def test_reset_restores_the_default(self) -> None:
        set_billing_provider(StripeBillingProvider())
        reset_billing_provider()
        assert isinstance(get_billing_provider(), UnlimitedBillingProvider)

    def test_both_implementations_satisfy_the_protocol(self) -> None:
        assert isinstance(UnlimitedBillingProvider(), BillingProvider)
        assert isinstance(StripeBillingProvider(), BillingProvider)


class TestUnlimitedProvider:
    """The open-source default: no tiers, no caps, no subscription."""

    def test_no_subscription_required(self) -> None:
        assert UnlimitedBillingProvider().requires_subscription() is False

    @pytest.mark.parametrize("tier", [None, "", "lite", "nonsense"])
    def test_every_cap_is_unlimited(self, tier) -> None:
        provider = UnlimitedBillingProvider()
        assert provider.turns_cap(tier) is None
        assert provider.daily_turns_cap(tier) is None
        assert provider.daily_token_cap(tier) is None

    def test_period_days_is_a_nominal_month(self) -> None:
        assert UnlimitedBillingProvider().period_days(None) == 30


class TestStripeProvider:
    """The hosted adapter reads the existing tier tables verbatim."""

    def test_subscription_is_required(self) -> None:
        assert StripeBillingProvider().requires_subscription() is True

    def test_caps_match_the_tier_tables(self) -> None:
        from extensions.auth.server.stripe_routes import (
            TIER_CAPS,
            TIER_DAILY_CAPS,
        )

        provider = StripeBillingProvider()
        for tier, cap in TIER_CAPS.items():
            assert provider.turns_cap(tier) == cap
        for tier, cap in TIER_DAILY_CAPS.items():
            assert provider.daily_turns_cap(tier) == cap

    def test_unknown_tier_is_zero_not_unlimited(self) -> None:
        """None means unlimited, so an unknown tier must not return it.

        Reading an unrecognised tier as unlimited would turn a typo, or
        a tier dropped from the tables, into free access.
        """
        provider = StripeBillingProvider()
        assert provider.turns_cap("no-such-tier") == 0
        assert provider.daily_turns_cap("no-such-tier") == 0
        assert provider.daily_token_cap("no-such-tier") == 0

    def test_missing_tier_is_zero(self) -> None:
        provider = StripeBillingProvider()
        assert provider.turns_cap(None) == 0
        assert provider.turns_cap("") == 0


def _account(tier: str | None, is_superuser: bool = False) -> MagicMock:
    acct = MagicMock()
    acct.is_superuser = is_superuser
    acct.stripe_subscription_tier = tier
    acct.stripe_current_period_end = None
    acct.tenant_schema = "tenant_test"
    return acct


def _session(account) -> MagicMock:
    session = MagicMock()
    session.get.return_value = account
    session.__enter__ = MagicMock(return_value=session)
    session.__exit__ = MagicMock(return_value=False)
    return session


def _get_quota(tier: str | None):
    from projects.uwuchat.server import quota_service

    session = _session(_account(tier))
    with patch.object(
        quota_service, "public_session_scope", return_value=session
    ):
        session.execute.return_value.scalar_one.return_value = 0
        return quota_service.get_quota(1)


class TestProductIgnoresTheProvider:
    """UwUchat quota_service never consults the billing provider."""

    def test_self_hosted_account_without_a_tier_is_unlimited(self) -> None:
        """The case that used to be impossible without Stripe."""
        result = _get_quota(None)
        assert result["turns_cap"] is None
        assert result["daily_cap"] is None

    def test_self_hosted_account_without_a_tier_may_chat(self) -> None:
        from projects.uwuchat.server import quota_service

        quota = dict(_get_quota(None))
        with patch.object(
            quota_service, "get_quota", return_value=quota
        ):
            assert quota_service.is_over_quota(1) is False

    def test_stripe_provider_still_answers_its_tables(
        self,
    ) -> None:
        """Framework retention: caps stay readable for other
        deployments that do consult a billing provider."""
        from extensions.auth.server.stripe_routes import (
            TIER_CAPS,
            TIER_DAILY_CAPS,
        )

        provider = StripeBillingProvider()
        assert provider.turns_cap("free") == TIER_CAPS["free"]
        daily = provider.daily_turns_cap("free")
        assert daily == TIER_DAILY_CAPS["free"]
        assert provider.turns_cap("lite") == TIER_CAPS["lite"]
        lite_daily = provider.daily_turns_cap("lite")
        assert lite_daily == TIER_DAILY_CAPS["lite"]

    def test_product_quota_ignores_registered_stripe(
        self,
    ) -> None:
        """A registered Stripe provider cannot cap the product."""
        set_billing_provider(StripeBillingProvider())
        for tier in (None, "lite"):
            result = _get_quota(tier)
            assert result["turns_cap"] is None
            assert result["daily_cap"] is None
            assert result["tier"] is None
            assert result["has_access"] is True
            assert result["is_unlimited"] is True

    def test_product_never_blocks_past_stripe_caps(self) -> None:
        """Core chat checks allow the send whatever is registered."""
        from projects.uwuchat.server import quota_service

        set_billing_provider(StripeBillingProvider())
        assert quota_service.is_over_quota(1) is False
        assert quota_service.is_over_daily_token_limit(1) is False


class TestAuthExtensionRegisters:
    """Auth claims billing only when Stripe is actually configured."""

    @staticmethod
    def _reload_auth_config() -> None:
        import importlib

        reset_billing_provider()
        importlib.reload(
            importlib.import_module("extensions.auth.config")
        )

    def test_with_stripe_configured_the_provider_is_installed(
        self, monkeypatch
    ) -> None:
        monkeypatch.setenv("STRIPE_API_KEY", "sk_test_fake")
        self._reload_auth_config()
        assert isinstance(get_billing_provider(), StripeBillingProvider)

    def test_without_stripe_billing_stays_unlimited(
        self, monkeypatch
    ) -> None:
        """A self-hosted install must not be locked out by auth.

        Auth is not optional the way billing is — accounts need it. If
        it claimed billing unconditionally, requires_subscription()
        would be true everywhere, nobody self-hosting would have a
        Stripe tier, and every account would be permanently over quota.
        """
        monkeypatch.delenv("STRIPE_API_KEY", raising=False)
        self._reload_auth_config()
        assert isinstance(get_billing_provider(), UnlimitedBillingProvider)

    def test_blank_stripe_key_counts_as_unconfigured(
        self, monkeypatch
    ) -> None:
        monkeypatch.setenv("STRIPE_API_KEY", "   ")
        self._reload_auth_config()
        assert isinstance(get_billing_provider(), UnlimitedBillingProvider)


class TestSelfHostedEndToEnd:
    """The open-source path: accounts, no billing extension configured."""

    def test_fresh_account_with_no_tier_can_chat(
        self, monkeypatch
    ) -> None:
        """#119: onboarding must not be paywalled when nobody sells it."""
        from projects.uwuchat.server import quota_service

        monkeypatch.delenv("STRIPE_API_KEY", raising=False)
        TestAuthExtensionRegisters._reload_auth_config()

        quota = dict(_get_quota(None))
        assert quota["turns_cap"] is None
        with patch.object(
            quota_service, "get_quota", return_value=quota
        ):
            assert quota_service.is_over_quota(1) is False


class TestProtocolShape:
    """A third-party provider only needs these five methods."""

    def test_a_minimal_custom_provider_is_accepted(self) -> None:
        custom = SimpleNamespace(
            requires_subscription=lambda: False,
            turns_cap=lambda tier: 5,
            daily_turns_cap=lambda tier: 1,
            daily_token_cap=lambda tier: 100,
            period_days=lambda tier: 7,
        )
        assert isinstance(custom, BillingProvider)
        set_billing_provider(custom)
        assert get_billing_provider().turns_cap("anything") == 5
