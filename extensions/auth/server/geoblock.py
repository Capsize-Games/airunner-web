"""EU/UK geoblocking — IP-based region check for registration and login.

The blocked country list is read from the ``AIRUNNER_BLOCKED_COUNTRY_CODES``
environment variable as a comma-separated list of ISO 3166-1 alpha-2 codes.
When unset, it defaults to the EU/EEA, the UK, and other jurisdictions with
a GDPR-equivalent special-category-data regime.

**The block fails closed.**  A request whose country cannot be resolved is
denied, because an unresolvable country is not evidence of an allowed one:
the free lookup tier starts refusing requests exactly when traffic is
highest, and treating each refusal as "allow" would suspend the block
precisely at launch scale.  A deployment that geoblocks must therefore
configure ``AIRUNNER_GEOIP_API_KEY`` (see ``geoip_lookup``) — on the free
tier, provider saturation turns into user-visible denials.

Requests with no public client IP at all (loopback, LAN, a test
transport) are a different case and stay allowed: there is no client
location to resolve, rather than a location that could not be read.

IP-based geolocation is inherently imperfect (VPNs, proxies). This is an
accepted limitation — no VPN detection is attempted.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import os

from fastapi import Request as FastAPIRequest

from extensions.auth.server.geoip_lookup import (
    GeoLookupError,
    geoip_enabled,
    lookup_country,
)

logger = logging.getLogger(__name__)

_BLOCK_MESSAGE = (
    "UwUchat is not available in your region. "
    "This is a deliberate product decision — we are not "
    "currently accepting users from the European Union, "
    "European Economic Area, or the United Kingdom. "
    "We apologize for the inconvenience."
)

# ── EU/EEA member states (ISO 3166-1 alpha-2) ──────────────────────────
# Includes the 27 EU member states plus the 3 EEA-but-non-EU states
# (Norway, Iceland, Liechtenstein) which are bound by materially the
# same GDPR-equivalent regime via the EEA agreement.
_EU_EEA_CODES: frozenset[str] = frozenset({
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR",
    "DE", "GR", "HU", "IE", "IT", "LV", "LT", "LU", "MT", "NL",
    "PL", "PT", "RO", "SK", "SI", "ES", "SE",  # EU-27 (without UK)
    "NO", "IS", "LI",  # EEA non-EU
})

_UK_CODE: frozenset[str] = frozenset({"GB"})

# Non-EU/EEA jurisdictions with a GDPR-equivalent "special category /
# sensitive personal data" regime — default-prohibited processing
# absent consent, not just a general consent requirement:
#   CH — Switzerland: revised FADP (2023), closely mirrors GDPR
#        including a near-identical sensitive-data category. Not EU/EEA,
#        so it needs its own entry.
#   KR — South Korea: PIPA, widely regarded as at least as strict as
#        GDPR, with rigorous explicit-consent requirements.
#   BR — Brazil: LGPD, explicitly modeled on GDPR with a near-identical
#        sensitive personal data list.
#   CN — China: PIPL, strict sensitive-personal-information category
#        plus data-localization/cross-border-transfer rules that add
#        complexity beyond consent alone.
#
# Deliberately NOT included: Japan (APPI), India (DPDP Act), Canada
# (PIPEDA) — all consent-based regimes without a GDPR-style default
# prohibition, handled instead via an explicit consent flow at
# registration rather than a hard block. See the sensitive-data
# consent plan for that mechanism.
_OTHER_STRICT_CODES: frozenset[str] = frozenset({
    "CH", "KR", "BR", "CN",
})

# Headers checked for the real client IP when behind a reverse proxy.
# Ordered by decreasing trust — the outermost proxy's header is last.
_FORWARDED_HEADERS = ("x-forwarded-for", "x-real-ip")

# Fallback trusted-proxy CIDR: the RFC1918 range Docker allocates its
# bridge networks from, i.e. where this stack's reverse proxy sits.  It
# is deliberately only a fallback — every peer in the range is trusted
# to assert the client's IP, so a deployment sharing that network with
# anything untrusted must narrow it via AIRUNNER_TRUSTED_PROXY_CIDRS to
# the proxy's own address.  10.0.0.0/8 used to be trusted as well; it
# is not a Docker bridge range, so it only ever widened the surface.
_DEFAULT_TRUSTED_PROXY_CIDRS = "172.16.0.0/12"


def trusted_proxy_cidrs() -> tuple[str, ...]:
    """Return the CIDRs whose peers may assert a forwarded client IP.

    Read per call rather than at import so deployment configuration and
    tests actually take effect.
    """
    raw = (
        os.environ.get("AIRUNNER_TRUSTED_PROXY_CIDRS")
        or _DEFAULT_TRUSTED_PROXY_CIDRS
    )
    return tuple(c.strip() for c in raw.split(",") if c.strip())


def blocked_country_codes() -> frozenset[str]:
    """Return the configured blocked ISO country codes.

    Reads from the ``AIRUNNER_BLOCKED_COUNTRY_CODES`` env var. When unset,
    defaults to EU/EEA member states, the UK, and other jurisdictions with
    a GDPR-equivalent special-category-data regime (Switzerland, South
    Korea, Brazil, Japan, China). When set, the value is used as-is
    (comma-separated ISO codes).

    This is config-driven so the region list can be adjusted without a
    code change — EU accession, UK status changes, etc.
    """
    raw = (os.environ.get("AIRUNNER_BLOCKED_COUNTRY_CODES") or "").strip()
    if raw:
        return frozenset(
            c.strip().upper() for c in raw.split(",") if c.strip()
        )
    # Default: EU-27 + EEA + UK + other GDPR-equivalent jurisdictions
    return _EU_EEA_CODES | _UK_CODE | _OTHER_STRICT_CODES


def _is_trusted_proxy(ip: str) -> bool:
    """Return ``True`` if *ip* is within a trusted proxy CIDR range."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for cidr_str in trusted_proxy_cidrs():
        try:
            network = ipaddress.ip_network(cidr_str, strict=False)
        except ValueError:
            continue
        if addr in network:
            return True
    return False


def _forwarded_chain(value: str) -> list[str]:
    """Split a forwarding header into its non-empty hops, in order."""
    return [part.strip() for part in value.split(",") if part.strip()]


def _nearest_untrusted_hop(chain: list[str]) -> str | None:
    """Return the closest address in *chain* that is not our own proxy.

    The chain is read **right to left**.  Every proxy appends the peer
    it accepted the request from, so the rightmost entries are the ones
    our own infrastructure wrote and the leftmost are whatever the
    client sent.  Walking from the right and skipping our own hops
    yields the nearest address we actually observed.
    """
    for candidate in reversed(chain):
        if _is_trusted_proxy(candidate):
            continue
        try:
            ipaddress.ip_address(candidate)
        except ValueError:
            # Our proxies write real addresses, so a malformed hop is
            # something the client wrote with nothing appended after
            # it.  The header is unusable rather than authoritative.
            return None
        return candidate
    return None


def _forwarded_client_ip(request: FastAPIRequest) -> str | None:
    """Return the client IP asserted by a forwarding header.

    Only the portion of the chain written by our own proxies can be
    believed.  Reading ``X-Forwarded-For`` left to right trusts the
    part the client controls: a request carrying
    ``X-Forwarded-For: 10.0.0.1`` arrives at the application as
    ``10.0.0.1, <real client>`` once the proxy appends, and taking the
    leftmost entry hands back the attacker's private address.  That
    reaches the "nothing to geolocate" branch and skips the region
    check, so a single request header defeated the block entirely.

    Reading right to left instead returns the address our proxy
    observed, which the client cannot forge — it can only prepend.
    Every proxy hop in front of the application must therefore appear
    in ``trusted_proxy_cidrs()``, or the nearest one is mistaken for
    the client and geolocated in its place.
    """
    for header in _FORWARDED_HEADERS:
        value = request.headers.get(header, "").strip()
        if not value:
            continue
        hop = _nearest_untrusted_hop(_forwarded_chain(value))
        if hop is None:
            continue
        return hop
    return None


def _extract_client_ip(request: FastAPIRequest) -> str | None:
    """Extract the real client IP from the request.

    ``X-Forwarded-For`` and ``X-Real-IP`` headers are only honoured
    when the immediate peer (``request.client.host``) is a known
    trusted proxy.  Otherwise the headers are ignored — any client
    can spoof them — and ``request.client.host`` is used directly.
    """
    peer_host = (
        request.client.host if request.client is not None else None
    )
    if peer_host and _is_trusted_proxy(peer_host):
        forwarded = _forwarded_client_ip(request)
        if forwarded is not None:
            return forwarded

    return peer_host


async def resolve_country(request: FastAPIRequest) -> str | None:
    """Return the ISO country code for the client IP, or ``None``.

    ``None`` means "no country to resolve": a missing client IP, or
    one that is not a public address.  A lookup that was attempted
    and failed
    raises :class:`GeoLookupError` instead, so a caller enforcing a
    compliance block can tell an outage apart from an allowed region.

    This is the **single country-resolution entry point** for the
    codebase.  Both ``check_geoblock`` and the sensitive-data consent
    check call this function so there is exactly one IP→country
    resolution path.

    When GeoIP is disabled (``AIRUNNER_GEOIP_ENABLED`` — UwUchat's
    Local Node default) no lookup runs and ``None`` is returned,
    exactly like a non-public client IP: no country-based gate
    applies and no client IP leaves the box.
    """
    if not geoip_enabled():
        return None
    client_ip = _extract_client_ip(request)
    if not client_ip or not _is_public_ip(client_ip):
        return None

    return await asyncio.to_thread(lookup_country, client_ip)


async def resolve_country_or_none(
    request: FastAPIRequest,
) -> str | None:
    """Like :func:`resolve_country`, but ``None`` on lookup failure.

    For callers whose decision only *adds* an obligation when the
    country is known — the sensitive-data consent gate — where an
    unresolved country is correctly handled as "no extra gate" and
    must not turn into a 500.
    """
    try:
        return await resolve_country(request)
    except GeoLookupError:
        logger.warning("Country lookup failed; treating region as unknown")
        return None


async def check_geoblock(request: FastAPIRequest) -> str | None:
    """Return a user-facing message if the client must be blocked, or
    ``None`` if access is allowed.

    Private/reserved addresses and requests with no client IP are
    allowed — there is no client location to check.  A country that
    could not be looked up is **blocked**: see the module docstring.
    """
    try:
        country = await resolve_country(request)
    except GeoLookupError:
        logger.warning(
            "Geoblock lookup failed — denying access (fail closed)"
        )
        return _BLOCK_MESSAGE
    if country is None:
        return None

    blocked = blocked_country_codes()
    if country in blocked:
        logger.info(
            "Geoblock rejected access from %s", country
        )
        return _BLOCK_MESSAGE

    return None


def _is_public_ip(ip: str) -> bool:
    """Return whether *ip* is a well-formed, globally routable address.

    Anything else — a private range, or a peer identifier that is not an
    IP at all, as ASGI test transports and unix sockets produce — has no
    location to resolve.  That is distinct from a lookup that failed:
    there was never a public client address to ask about, so the region
    check does not apply and must not fail closed on it.

    "Globally routable" is ``is_global``, not merely "not private".
    The two differ: shared address space (100.64.0.0/10, RFC 6598) is
    ``is_private is False`` *and* ``is_global is False``, so a
    not-private test would send carrier-NAT clients — mobile networks
    and satellite ISPs among them — to the provider and lock them out
    on a failed lookup.
    """
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return addr.is_global


def _is_private_ip(ip: str) -> bool:
    """Return True for any address that is not globally routable.

    The inverse of :func:`_is_public_ip` for well-formed addresses:
    loopback, RFC 1918 private ranges, RFC 6598 shared address space,
    link-local, unique-local and reserved blocks all qualify.  A value
    that is not an IP at all is not an address to trust, so it is
    False here and False in :func:`_is_public_ip` alike.
    """
    try:
        ipaddress.ip_address(ip)
    except ValueError:
        return False
    return not _is_public_ip(ip)
