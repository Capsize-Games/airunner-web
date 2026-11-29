"""Offline-gate endpoint classification for LLM backends.

Split out of ``policy`` to keep that module within the
file-size limit; ``policy`` re-exports these names.
"""

from __future__ import annotations

import ipaddress
from urllib.parse import urlparse

KEYLESS_PLACEHOLDER = "local-node"

_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def _endpoint_host(base_url: str | None) -> str:
    """Return the lower-cased host of *base_url*, or empty."""
    if not base_url or not str(base_url).strip():
        return ""
    host = urlparse(str(base_url).strip()).hostname or ""
    return host.strip().lower()


def _host_class(host: str) -> str:
    """Classify *host*: loopback, private, public, or invalid."""
    if not host:
        return "invalid"
    if host in _LOOPBACK_HOSTS:
        return "loopback"
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return "public"
    if addr.is_loopback:
        return "loopback"
    if (
        addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
    ):
        return "invalid"
    if addr.is_private:
        return "private"
    return "public"


def llm_endpoint_allowed(
    base_url: str | None, api_key: str | None = None
) -> bool:
    """Return whether one LLM endpoint may be reached.

    With the offline gate unset this is always true (hosted
    parity; per-service consent still applies on top). While
    the gate is engaged: loopback endpoints are always
    allowed, private/LAN endpoints are allowed (a non-
    loopback base URL can only arrive via explicit user
    configuration — every built-in default is loopback), and
    a public endpoint is allowed only with the user's own
    API key. Everything else stays blocked.
    """
    from airunner_engine.conf.env_flags import is_offline_mode

    if not is_offline_mode():
        return True
    host_class = _host_class(_endpoint_host(base_url))
    if host_class in ("loopback", "private"):
        return True
    if host_class == "public":
        key = str(api_key).strip() if api_key else ""
        return bool(key and key != KEYLESS_PLACEHOLDER)
    return False


def is_keyless_llm_endpoint(base_url: str | None) -> bool:
    """Return whether *base_url* may be used without a key.

    Only loopback/private endpoints qualify: those are the
    user's own servers, where a keyless placeholder is safe.
    A public or unusable endpoint is never keyless.
    """
    return _host_class(_endpoint_host(base_url)) in (
        "loopback",
        "private",
    )


__all__ = [
    "KEYLESS_PLACEHOLDER",
    "is_keyless_llm_endpoint",
    "llm_endpoint_allowed",
]
