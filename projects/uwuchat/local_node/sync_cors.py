"""ASGI CORS and Private Network Access middleware for Local Node sync."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

from starlette.requests import Request

from projects.uwuchat.local_node.sync_routes import (
    dispatch_device_auth_sync,
)

_SYNC_PREFIX = "/api/v1/uwuchat/sync"
_LOOPBACK_ORIGIN_RE = re.compile(
    r"^http://(localhost|127\.0\.0\.1|\[::1\])(:\d{1,5})?$",
    re.IGNORECASE,
)
_HOSTED_ORIGINS = frozenset({"https://uwuchat.com"})
_STRIP_CORS = frozenset(
    {
        b"access-control-allow-origin",
        b"access-control-allow-private-network",
        b"access-control-allow-credentials",
    }
)

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


def is_allowed_sync_origin(origin: str) -> bool:
    """Return True when *origin* is a trusted sync origin or loopback."""
    clean = origin.strip()
    if clean in _HOSTED_ORIGINS:
        return True
    return bool(_LOOPBACK_ORIGIN_RE.match(clean))


def _header_value(headers: list[tuple[bytes, bytes]], name: bytes) -> str:
    """Return decoded value for *name* (lowercase) from ASGI headers."""
    for key, val in headers:
        if key.lower() == name:
            return val.decode("latin-1").strip()
    return ""


def _preflight_headers(
    origin: str, pna_requested: bool
) -> list[tuple[bytes, bytes]]:
    """Build CORS/PNA headers for an allowed preflight request."""
    out: list[tuple[bytes, bytes]] = [
        (b"access-control-allow-origin", origin.encode("latin-1")),
        (b"vary", b"Origin"),
        (b"access-control-allow-methods", b"GET, POST, DELETE, OPTIONS"),
        (
            b"access-control-allow-headers",
            b"Content-Type, Authorization, X-UwUChat-Device-Token",
        ),
        (b"access-control-max-age", b"600"),
    ]
    if pna_requested:
        out.append((b"access-control-allow-private-network", b"true"))
    return out


def _rewrite_response_headers(
    raw: list[tuple[bytes, bytes]], origin: str, allowed: bool, pna: bool
) -> list[tuple[bytes, bytes]]:
    """Strip inner CORS headers and emit sync-scoped CORS/PNA headers."""
    out = [(k, v) for k, v in raw if k.lower() not in _STRIP_CORS]
    if allowed:
        out.append((b"access-control-allow-origin", origin.encode("latin-1")))
        out.append((b"vary", b"Origin"))
        if pna:
            out.append((b"access-control-allow-private-network", b"true"))
    return out


async def _send_empty(
    send: Send, status: int, headers: list[tuple[bytes, bytes]]
) -> None:
    """Send an empty HTTP response with *status* and *headers*."""
    await send(
        {"type": "http.response.start", "status": status, "headers": headers}
    )
    await send({"type": "http.response.body", "body": b""})


class SyncCorsMiddleware:
    """Apply paired/loopback CORS and PNA headers to Local Node sync."""

    def __init__(self, app: ASGIApp) -> None:
        """Store wrapped ASGI application."""
        self.app = app

    async def __call__(
        self, scope: Scope, receive: Receive, send: Send
    ) -> None:
        """Handle sync CORS/PNA preflights and response headers."""
        path = str(scope.get("path", ""))
        if scope.get("type") != "http" or not path.startswith(_SYNC_PREFIX):
            await self.app(scope, receive, send)
            return
        headers = list(scope.get("headers", []))
        origin = _header_value(headers, b"origin")
        allowed = bool(origin) and is_allowed_sync_origin(origin)
        pna_hdr = _header_value(
            headers, b"access-control-request-private-network"
        )
        pna = pna_hdr.lower() == "true"
        if scope.get("method") == "OPTIONS":
            hdrs = _preflight_headers(origin, pna) if allowed else []
            await _send_empty(send, 204 if allowed else 403, hdrs)
            return
        await self._forward(scope, receive, send, origin, allowed, pna)

    def _wrap_send(
        self, send: Send, origin: str, allowed: bool, pna: bool
    ) -> Send:
        """Return ASGI send wrapper applying sync CORS/PNA headers."""

        async def wrapped_send(msg: MutableMapping[str, Any]) -> None:
            if msg.get("type") == "http.response.start":
                hdrs = _rewrite_response_headers(
                    list(msg.get("headers", [])), origin, allowed, pna
                )
                msg = {**msg, "headers": hdrs}
            await send(msg)

        return wrapped_send

    async def _forward(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
        origin: str,
        allowed: bool,
        pna: bool,
    ) -> None:
        """Forward non-preflight request with filtered sync CORS headers."""
        wrapped = self._wrap_send(send, origin, allowed, pna)
        handled = await dispatch_device_auth_sync(Request(scope, receive))
        if handled is not None:
            await handled(scope, receive, wrapped)
            return
        await self.app(scope, receive, wrapped)


__all__ = ["SyncCorsMiddleware", "is_allowed_sync_origin"]
