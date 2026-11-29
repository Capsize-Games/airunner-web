"""Client IP → ISO country lookup, with a bounded cache and retry.

Split out of ``geoblock`` so the region policy (which countries are
blocked, how a request's IP is derived) stays separate from the
mechanics of asking a provider.

The important contract is that a failed lookup is **reported**, not
silently turned into "unknown".  ``geoblock`` must be able to tell
"this client is in an allowed country" apart from "nobody answered",
because those two cases have opposite correct outcomes for a
compliance block.

Provider selection:

* ``AIRUNNER_GEOIP_API_KEY`` set → the keyed HTTPS endpoint.
* unset → the free, keyless, plain-HTTP tier. Provider refusals become
  blocked requests now that the caller fails closed.

The whole lookup is switchable: ``AIRUNNER_GEOIP_ENABLED`` (env,
then settings overlay; framework default on, UwUchat ships it off
for its Local Node profile) — when off, ``geoblock`` resolves no
country at all and no client IP leaves the box.

Cache operations are synchronized because callers offload lookups to
worker threads. Network requests and retry delays never hold the lock.
"""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import time
from contextlib import closing
from threading import Lock
from urllib.request import Request, urlopen

logger = logging.getLogger(__name__)

#: Cache entries live this long before the provider is asked again.
_CACHE_TTL = 300
#: Hard cap on cache size so a flood of distinct IPs cannot exhaust
#: memory. Roughly 10k distinct clients per 5-minute window.
_CACHE_MAX_ENTRIES = 10_000

#: A single attempt's socket timeout, and the pause before the retry.
_REQUEST_TIMEOUT = 3
_RETRY_DELAY = 0.25
_ATTEMPTS = 2

_cache: dict[str, tuple[str, float]] = {}
_cache_lock = Lock()


class GeoLookupError(RuntimeError):
    """The client's country could not be determined.

    Raised for a malformed IP, a provider error, an invalid response,
    a timeout, or a rate-limit refusal.
    """


def geoip_enabled() -> bool:
    """Return whether GeoIP country lookups may run at all."""
    from airunner_engine.conf.env_flags import flag_enabled

    return flag_enabled("AIRUNNER_GEOIP_ENABLED", True)


def _provider_url(ip: str) -> str:
    """Return the lookup URL for *ip* for the configured provider."""
    key = (os.environ.get("AIRUNNER_GEOIP_API_KEY") or "").strip()
    if key:
        return (
            f"https://pro.ip-api.com/json/{ip}"
            f"?fields=countryCode&key={key}"
        )
    return f"http://ip-api.com/json/{ip}?fields=countryCode"


def _cache_get(ip: str, now: float) -> str | None:
    """Return a live cached country for *ip*, or ``None``."""
    with _cache_lock:
        cached = _cache.get(ip)
        if cached is not None and cached[1] > now:
            return cached[0]
    return None


def _cache_put(ip: str, country: str, now: float) -> None:
    """Store *country* for *ip*, evicting under the same lock."""
    with _cache_lock:
        if len(_cache) >= _CACHE_MAX_ENTRIES:
            for key in [k for k, v in _cache.items() if v[1] <= now]:
                del _cache[key]
        if ip not in _cache and len(_cache) >= _CACHE_MAX_ENTRIES:
            oldest = min(_cache, key=lambda k: _cache[k][1])
            del _cache[oldest]
        _cache[ip] = (country, now + _CACHE_TTL)


def clear_cache() -> None:
    """Drop every cached lookup (used by tests)."""
    with _cache_lock:
        _cache.clear()


def _country_from_payload(data: object) -> str:
    """Validate the response shape and normalize its alpha-2 code."""
    if not isinstance(data, dict):
        raise GeoLookupError("geo provider returned an invalid payload")
    country = data.get("countryCode")
    if not isinstance(country, str):
        raise GeoLookupError("geo provider returned no valid country code")
    country = country.strip()
    if len(country) != 2 or not country.isascii() or not country.isalpha():
        raise GeoLookupError("geo provider returned an invalid country code")
    return country.upper()


def _fetch_country(ip: str) -> str:
    """Fetch a country; report transport and payload failures uniformly."""
    try:
        # The scheme and host are fixed, and the caller validates *ip*.
        req = Request(
            _provider_url(ip), headers={"User-Agent": "UwUchat/1.0"}
        )
        resp = urlopen(req, timeout=_REQUEST_TIMEOUT)  # nosec B310
        with closing(resp):
            data = json.loads(resp.read().decode())
    except Exception as exc:
        raise GeoLookupError("geo provider request failed") from exc
    return _country_from_payload(data)


def _lookup_with_retry(ip: str) -> str:
    """Retry failed lookups without caching an unresolved country."""
    last: GeoLookupError | None = None
    for attempt in range(_ATTEMPTS):
        try:
            return _fetch_country(ip)
        except GeoLookupError as exc:
            last = exc
            if attempt + 1 < _ATTEMPTS:
                time.sleep(_RETRY_DELAY)
    logger.warning("Geo lookup failed after %d attempts", _ATTEMPTS)
    raise GeoLookupError("geo lookup exhausted retries") from last


def lookup_country(ip: str) -> str:
    """Return the normalized country code, or raise ``GeoLookupError``.

    Blocking: callers should offload this via ``asyncio.to_thread``.
    Validate the address before constructing a provider URL.
    """
    try:
        ipaddress.ip_address(ip)
    except ValueError as exc:
        raise GeoLookupError(f"malformed IP: {ip!r}") from exc
    cached = _cache_get(ip, time.time())
    if cached is not None:
        return cached
    country = _lookup_with_retry(ip)
    _cache_put(ip, country, time.time())
    return country


__all__ = [
    "GeoLookupError",
    "clear_cache",
    "geoip_enabled",
    "lookup_country",
]
