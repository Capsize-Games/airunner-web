"""GeoIP provider failures must not escape into auth or consent routes."""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from unittest.mock import MagicMock, patch

import pytest
from starlette.requests import Request

from extensions.auth.server import geoblock
from extensions.auth.server import geoip_lookup as geo

_IP = "8.8.8.8"
_BAD_PAYLOADS = (
    b"null",
    b"[]",
    b'"unexpected string"',
    b"42",
    b"true",
    b"{}",
    b'{"countryCode": null}',
    b'{"countryCode": 123}',
    b'{"countryCode": []}',
    b'{"countryCode": {}}',
    b'{"countryCode": ""}',
    b'{"countryCode": "   "}',
    b'{"countryCode": "USA"}',
    b'{"countryCode": "12"}',
    b'{"countryCode": "\\u00e9\\u00e9"}',
    b'{"countryCode": "\\u00df"}',
    b"not json",
)


@pytest.fixture()
def provider() -> Iterator[MagicMock]:
    """Isolate the cache and replace all external network requests."""
    geo.clear_cache()
    with patch.object(geo, "urlopen") as fetch:
        with patch.object(geo.time, "sleep"):
            try:
                yield fetch
            finally:
                geo.clear_cache()


def _serve(provider: MagicMock, payload: bytes) -> None:
    """Return a fresh, closable response for each request attempt."""
    provider.side_effect = lambda *_args, **_kwargs: BytesIO(payload)


def _request(host: str | None = _IP) -> Request:
    """Build a real ASGI request without starting an application."""
    return Request({
        "type": "http",
        "method": "GET",
        "path": "/auth/login",
        "headers": [],
        "client": (host, 1234) if host is not None else None,
    })


@pytest.mark.parametrize("payload", _BAD_PAYLOADS)
def test_invalid_payload_is_retried_and_not_cached(
    provider: MagicMock, payload: bytes,
) -> None:
    """Wrong JSON shapes and country types use the documented error."""
    _serve(provider, payload)
    with pytest.raises(geo.GeoLookupError):
        geo.lookup_country(_IP)
    assert provider.call_count == geo._ATTEMPTS
    assert geo._cache_get(_IP, 0.0) is None


def test_malformed_response_can_recover_on_retry(
    provider: MagicMock,
) -> None:
    """An invalid first response must not prevent a successful retry."""
    first = BytesIO(b"[]")
    second = BytesIO(b'{"countryCode": " us "}')
    provider.side_effect = [first, second]
    assert geo.lookup_country(_IP) == "US"
    assert geo.lookup_country(_IP) == "US"
    assert provider.call_count == 2
    assert first.closed and second.closed


@pytest.mark.parametrize("payload", _BAD_PAYLOADS)
@pytest.mark.asyncio
async def test_malformed_provider_response_fails_geoblock_closed(
    provider: MagicMock, payload: bytes,
) -> None:
    """Exercise the real lookup, not a preconstructed GeoLookupError."""
    _serve(provider, payload)
    assert await geoblock.check_geoblock(_request()) is not None
    assert provider.call_count == geo._ATTEMPTS


@pytest.mark.parametrize("payload", _BAD_PAYLOADS)
@pytest.mark.asyncio
async def test_malformed_provider_response_does_not_crash_consent(
    provider: MagicMock, payload: bytes,
) -> None:
    """The consent lookup treats malformed provider data as unknown."""
    _serve(provider, payload)
    assert await geoblock.resolve_country_or_none(_request()) is None
    assert provider.call_count == geo._ATTEMPTS


@pytest.mark.asyncio
async def test_lowercase_blocked_country_is_normalized(
    provider: MagicMock,
) -> None:
    """Country-code casing must not evade a configured block."""
    _serve(provider, b'{"countryCode": " de "}')
    with patch.object(
        geoblock, "blocked_country_codes", return_value=frozenset({"DE"}),
    ):
        assert await geoblock.check_geoblock(_request()) is not None


@pytest.mark.parametrize(
    "host",
    [None, "testclient", "127.0.0.1", "::1", "10.0.0.1", "192.168.1.2"],
)
@pytest.mark.asyncio
async def test_non_public_peers_still_skip_the_provider(
    provider: MagicMock, host: str | None,
) -> None:
    """Preserve missing-client, ASGI, loopback and LAN carve-outs."""
    provider.side_effect = AssertionError("unexpected network access")
    assert await geoblock.check_geoblock(_request(host)) is None
    assert await geoblock.resolve_country_or_none(_request(host)) is None
    provider.assert_not_called()


def test_failed_lookup_does_not_poison_a_later_success(
    provider: MagicMock,
) -> None:
    """Only validated country codes may populate the cache."""
    _serve(provider, b"[]")
    with pytest.raises(geo.GeoLookupError):
        geo.lookup_country(_IP)
    _serve(provider, b'{"countryCode": "JP"}')
    assert geo.lookup_country(_IP) == "JP"
    assert provider.call_count == geo._ATTEMPTS + 1


def _cache_round_trip(index: int) -> str | None:
    """Exercise eviction, reads and occasional clears from workers."""
    key = str(index)
    geo._cache_put(key, "US", 0.0)
    country = geo._cache_get(key, 0.0)
    if index % 13 == 0:
        geo.clear_cache()
    return country


def test_concurrent_cache_access_remains_bounded(
    provider: MagicMock,
) -> None:
    """Concurrent cache users must not invalidate eviction iteration."""
    with patch.object(geo, "_CACHE_MAX_ENTRIES", 4):
        with ThreadPoolExecutor(max_workers=8) as workers:
            results = list(workers.map(_cache_round_trip, range(512)))
        assert len(geo._cache) <= 4
    assert set(results) <= {"US", None}
    provider.assert_not_called()
