"""Regression tests for two ways the region check could be skipped.

Both are asserted through ``check_geoblock`` — the access decision —
rather than through the address extractor.  Proving that a forwarded
value was discarded says nothing about whether the request that
carried it ends up blocked, which is the property that matters.

1. **Carrier-NAT clients were geolocated and could be locked out.**
   Shared address space (100.64.0.0/10, RFC 6598) is neither private
   nor globally routable.  A "not private" test called it public, so
   mobile and satellite ISP clients were sent to the provider and, on
   a failed lookup, denied by the fail-closed path.

2. **A single request header defeated the block.**  ``X-Forwarded-For``
   was read left to right.  The proxy appends the address it observed,
   so a client sending ``X-Forwarded-For: 10.0.0.1`` produced
   ``10.0.0.1, <real client>`` at the application, and the leftmost
   entry — entirely client-controlled — reached the "nothing to
   geolocate" branch.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from extensions.auth.server import geoblock
from extensions.auth.server.geoblock import check_geoblock
from extensions.auth.server.geoip_lookup import clear_cache

TRUSTED_PROXY = "172.17.0.1"
BLOCKED_CLIENT = "8.8.8.8"
ALLOWED_CLIENT = "1.1.1.1"


@pytest.fixture(autouse=True)
def _clear_geo_cache():
    """Keep cached lookups from leaking between tests."""
    clear_cache()
    yield
    clear_cache()


@pytest.fixture
def asked():
    """Record every address handed to the geolocation provider."""
    return []


@pytest.fixture
def lookup(asked, monkeypatch):
    """Patch the provider, mapping one address to a blocked country."""

    def _lookup(ip: str) -> str:
        asked.append(ip)
        return "DE" if ip == BLOCKED_CLIENT else "US"

    monkeypatch.setattr(geoblock, "lookup_country", _lookup)
    monkeypatch.setattr(
        geoblock, "blocked_country_codes", lambda: frozenset({"DE"})
    )
    return _lookup


def _request(peer: str, headers: dict[str, str] | None = None):
    """Build a request stub with *peer* as the immediate client."""
    req = MagicMock()
    req.client.host = peer
    req.headers = headers or {}
    return req


class TestCarrierNatIsNotGeolocated:
    """Shared address space has no location to resolve."""

    @pytest.mark.parametrize(
        "client",
        ["100.64.0.1", "100.100.100.100", "100.127.255.254"],
    )
    async def test_shared_address_space_is_allowed(
        self, client, lookup, asked
    ) -> None:
        """A carrier-NAT client is allowed without a lookup."""
        result = await check_geoblock(_request(client))
        assert result is None
        assert asked == []

    async def test_failing_provider_does_not_lock_out_carrier_nat(
        self, monkeypatch, asked
    ) -> None:
        """A provider outage must not deny carrier-NAT clients.

        This is the lockout: the fail-closed path denies on a failed
        lookup, so treating these addresses as public turned an outage
        into a block for every client behind carrier NAT.
        """

        def _boom(ip: str) -> str:
            asked.append(ip)
            raise geoblock.GeoLookupError("provider down")

        monkeypatch.setattr(geoblock, "lookup_country", _boom)
        result = await check_geoblock(_request("100.64.0.1"))
        assert result is None
        assert asked == []

    async def test_public_client_is_still_geolocated(
        self, lookup, asked
    ) -> None:
        """The carve-out must not swallow real public addresses."""
        result = await check_geoblock(_request(BLOCKED_CLIENT))
        assert result is not None
        assert asked == [BLOCKED_CLIENT]


class TestForwardedChainCannotBeSpoofed:
    """The client may prepend; only the proxy's append is believed."""

    @pytest.mark.parametrize(
        "prepended",
        ["10.0.0.1", "127.0.0.1", "192.168.1.5", "100.64.0.1", "::1"],
    )
    async def test_prepending_an_address_does_not_bypass_the_block(
        self, prepended, lookup, asked
    ) -> None:
        """The real client is still the one geolocated and blocked."""
        req = _request(
            TRUSTED_PROXY,
            {"x-forwarded-for": f"{prepended}, {BLOCKED_CLIENT}"},
        )
        result = await check_geoblock(req)
        assert result is not None
        assert asked == [BLOCKED_CLIENT]

    async def test_prepending_does_not_block_an_allowed_client(
        self, lookup, asked
    ) -> None:
        """The fix must not turn prepending into a denial either."""
        req = _request(
            TRUSTED_PROXY,
            {"x-forwarded-for": f"10.0.0.1, {ALLOWED_CLIENT}"},
        )
        assert await check_geoblock(req) is None
        assert asked == [ALLOWED_CLIENT]

    async def test_trusted_hops_are_skipped(
        self, lookup, asked
    ) -> None:
        """Our own proxies are not mistaken for the client."""
        chain = f"10.0.0.1, {BLOCKED_CLIENT}, {TRUSTED_PROXY}"
        req = _request(TRUSTED_PROXY, {"x-forwarded-for": chain})
        result = await check_geoblock(req)
        assert result is not None
        assert asked == [BLOCKED_CLIENT]

    async def test_untrusted_peer_ignores_the_header_entirely(
        self, lookup, asked
    ) -> None:
        """A direct client cannot assert a country for itself."""
        req = _request(
            BLOCKED_CLIENT, {"x-forwarded-for": ALLOWED_CLIENT}
        )
        result = await check_geoblock(req)
        assert result is not None
        assert asked == [BLOCKED_CLIENT]

    async def test_malformed_hop_falls_back_to_the_peer(
        self, lookup, asked
    ) -> None:
        """Garbage with nothing appended after it is not usable.

        Our proxies write real addresses, so a malformed rightmost hop
        means the client wrote it and no proxy appended afterwards.
        """
        req = _request(
            TRUSTED_PROXY, {"x-forwarded-for": "not-an-ip"}
        )
        assert await check_geoblock(req) is None
        assert asked == []
