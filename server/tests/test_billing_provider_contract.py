"""The billing interface, its cap shape, and how it is resolved.

Three separate concerns, all of them contract rather than deployment
behaviour:

* the protocol a third-party provider has to satisfy;
* :class:`TierLimits`, the cap bundle a provider answers with;
* resolution order — an installed provider, then the module named by
  the ``BILLING_PROVIDER`` setting, then the unlimited default.

The end-to-end behaviour of the shipped providers lives in
``test_billing_provider.py``.
"""

from __future__ import annotations

import sys
import types
from types import SimpleNamespace

import pytest

from airunner_engine.billing import (
    BillingProvider,
    TierLimits,
    UnlimitedBillingProvider,
    get_billing_provider,
    reset_billing_provider,
    set_billing_provider,
)
from airunner_engine.billing import registry


@pytest.fixture(autouse=True)
def _reset_registry():
    """Never leak an installed or configured provider between tests."""
    reset_billing_provider()
    yield
    reset_billing_provider()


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


class TestTierLimits:
    """The cap shape: ``None`` means no cap, ``has_access`` means any."""

    def test_uncapped_limits_are_unlimited(self) -> None:
        limits = TierLimits()
        assert limits.is_unlimited is True
        assert limits.has_access is True
        assert limits.period_days == 30

    def test_capped_limits_are_not_unlimited(self) -> None:
        limits = TierLimits(
            turns_cap=100, daily_cap=10, daily_token_cap=500
        )
        assert limits.is_unlimited is False

    def test_no_access_limits_are_not_unlimited(self) -> None:
        """An account with no entitlement is capped however it is set."""
        limits = TierLimits(has_access=False)
        assert limits.is_unlimited is False


class TestResolutionOrder:
    """Installed provider, then BILLING_PROVIDER, then the default."""

    def test_default_provider_is_unlimited(self) -> None:
        assert isinstance(get_billing_provider(), UnlimitedBillingProvider)

    def test_configured_module_is_imported_and_used(
        self, monkeypatch
    ) -> None:
        stub = _StubProvider()
        monkeypatch.setitem(sys.modules, "billing_stub", _stub_module(stub))
        monkeypatch.setattr(
            registry, "configured_path", lambda: "billing_stub"
        )
        assert get_billing_provider() is stub

    def test_installed_provider_beats_the_configured_one(
        self, monkeypatch
    ) -> None:
        """An extension's explicit registration is authoritative."""
        configured = _StubProvider()
        installed = _StubProvider()
        monkeypatch.setitem(
            sys.modules, "billing_stub", _stub_module(configured)
        )
        monkeypatch.setattr(
            registry, "configured_path", lambda: "billing_stub"
        )
        set_billing_provider(installed)
        assert get_billing_provider() is installed

    def test_missing_configured_module_falls_back(
        self, monkeypatch
    ) -> None:
        """A module that cannot be imported must not break boot."""
        monkeypatch.setattr(
            registry, "configured_path", lambda: "no.such.module"
        )
        assert isinstance(
            get_billing_provider(), UnlimitedBillingProvider
        )

    def test_configured_module_without_factory_falls_back(
        self, monkeypatch
    ) -> None:
        monkeypatch.setitem(
            sys.modules, "billing_no_factory", types.ModuleType("x")
        )
        monkeypatch.setattr(
            registry, "configured_path", lambda: "billing_no_factory"
        )
        assert isinstance(
            get_billing_provider(), UnlimitedBillingProvider
        )


class TestConfiguredPath:
    """The dotted path comes from the BILLING_PROVIDER setting."""

    def test_reads_the_setting(self, monkeypatch) -> None:
        from airunner_engine.conf import settings

        monkeypatch.setattr(
            settings, "get", lambda name, default=None: "pkg.billing"
        )
        assert registry.configured_path() == "pkg.billing"

    def test_blank_setting_reads_as_empty(self, monkeypatch) -> None:
        from airunner_engine.conf import settings

        monkeypatch.setattr(
            settings, "get", lambda name, default=None: "   "
        )
        assert registry.configured_path() == ""


class _StubProvider:
    """Minimal BillingProvider implementation for resolution tests."""

    def requires_subscription(self) -> bool:
        """Return ``False`` — the stub never blocks an account."""
        return False

    def turns_cap(self, tier: str | None) -> int | None:
        """Return a finite per-period cap."""
        del tier
        return 10

    def daily_turns_cap(self, tier: str | None) -> int | None:
        """Return a finite daily cap."""
        del tier
        return 1

    def daily_token_cap(self, tier: str | None) -> int | None:
        """Return a finite daily token cap."""
        del tier
        return 100

    def period_days(self, tier: str | None) -> int:
        """Return a one-week period."""
        del tier
        return 7


def _stub_module(provider: _StubProvider) -> types.ModuleType:
    """Build a module exposing a get_billing_provider() factory."""
    module = types.ModuleType("billing_stub")
    module.get_billing_provider = lambda: provider
    return module
