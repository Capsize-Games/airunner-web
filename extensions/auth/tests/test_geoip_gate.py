"""GeoIP off-switch tests (EGRESS_INVENTORY F-6).

``AIRUNNER_GEOIP_ENABLED`` resolves env first, then the settings
overlay: framework default on, UwUchat ships it off, a hosted
deployment re-enables it explicitly. When off, country resolution
must return ``None`` without the provider ever being asked — no
client IP leaves the box.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from airunner_engine.conf import settings

_FLAG_ENVS = ("AIRUNNER_GEOIP_ENABLED", "AIRUNNER_PROJECT")


def _request() -> SimpleNamespace:
    """Return a request stand-in with a public client IP."""
    return SimpleNamespace(
        client=SimpleNamespace(host="8.8.8.8"),
        headers={},
    )


@pytest.fixture()
def clean_flags(monkeypatch: pytest.MonkeyPatch):
    """Clear GeoIP flag env vars and the cached settings store."""
    for name in _FLAG_ENVS:
        monkeypatch.delenv(name, raising=False)
    settings.invalidate()
    yield monkeypatch
    settings.invalidate()


@pytest.fixture()
def lookup_calls(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Record provider lookups instead of performing them."""
    calls: list[str] = []

    def _fake_lookup(ip: str) -> str:
        calls.append(ip)
        return "US"

    monkeypatch.setattr(
        "extensions.auth.server.geoblock.lookup_country",
        _fake_lookup,
    )
    return calls


def test_framework_default_geoip_on(
    clean_flags, lookup_calls: list[str]
) -> None:
    """No overlay and no env: lookups still run (framework default)."""
    from extensions.auth.server.geoblock import resolve_country

    assert asyncio.run(resolve_country(_request())) == "US"
    assert lookup_calls == ["8.8.8.8"]


def test_env_off_disables_lookup(
    clean_flags, lookup_calls: list[str]
) -> None:
    """Explicit env off: no country, and the provider is never asked."""
    from extensions.auth.server.geoblock import resolve_country

    clean_flags.setenv("AIRUNNER_GEOIP_ENABLED", "0")
    assert asyncio.run(resolve_country(_request())) is None
    assert lookup_calls == []


def test_uwuchat_overlay_defaults_geoip_off(
    clean_flags, lookup_calls: list[str]
) -> None:
    """UwUchat's conf overlay ships GeoIP off for local nodes."""
    from extensions.auth.server.geoblock import resolve_country

    clean_flags.setenv("AIRUNNER_PROJECT", "uwuchat")
    settings.invalidate()
    assert asyncio.run(resolve_country(_request())) is None
    assert lookup_calls == []


def test_explicit_env_reenables_geoip(
    clean_flags, lookup_calls: list[str]
) -> None:
    """A hosted UwUchat deployment can turn GeoIP back on."""
    from extensions.auth.server.geoblock import resolve_country

    clean_flags.setenv("AIRUNNER_PROJECT", "uwuchat")
    clean_flags.setenv("AIRUNNER_GEOIP_ENABLED", "1")
    settings.invalidate()
    assert asyncio.run(resolve_country(_request())) == "US"
    assert lookup_calls == ["8.8.8.8"]


def test_geoblock_allows_when_geoip_off(
    clean_flags, lookup_calls: list[str]
) -> None:
    """Disabled GeoIP must not fail closed into a region block."""
    from extensions.auth.server.geoblock import check_geoblock

    clean_flags.setenv("AIRUNNER_GEOIP_ENABLED", "0")
    assert asyncio.run(check_geoblock(_request())) is None
    assert lookup_calls == []
