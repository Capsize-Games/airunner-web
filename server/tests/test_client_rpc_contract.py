"""Client-spelling contract seed (D1-1/D1-7 drift gate, minimal).

Enumerates the WS-RPC spellings the shipped UwUChat client sends for
the families fixed by the D-02/D-03 aliases and asserts each one
resolves in the server registry. Grow the census family by family
from opened client call sites — never by guessing paths.

Client evidence (opened bodies):
- ``projects/uwuchat/client/api/chat.ts`` ``persistUwuGreeting``
  sends ``POST /api/v1/llm/uwu-greeting`` via ``request()``.
- ``projects/uwuchat/client/components/admin/PricingHealthTable.tsx``
  sends ``GET /api/v1/admin/pricing-health`` and
  ``POST /api/v1/admin/pricing-health/fix`` via ``request()``.
``request()`` is WS-RPC only (client/src/api/client-base.ts), so an
HTTP-only handler does not satisfy these spellings.
"""

from __future__ import annotations

import asyncio
from types import SimpleNamespace
from typing import Any

import pytest
from projects.uwuchat.server.routes.greeting_rpc import (
    legacy_greeting_rpc,
)

from airunner_engine.api.routes.events_rpc import (
    _dispatch_rpc,
    _find_rpc_handler,
)
from airunner_engine.api.routes.rpc_handlers import (
    _rpc_persist_chatbot_greeting,
)
from airunner_engine.api.routes.token_usage_routes import (
    _pricing_health,
    _pricing_health_fix,
)

# (method, client spelling, handler it must resolve to). The first
# entry of each family is the pre-existing registry spelling, kept
# working for backwards compatibility; the rest are client spellings.
CLIENT_RPC_SPELLINGS: list[tuple[str, str, Any]] = [
    (
        "POST",
        "/api/v1/llm/chatbot-greeting",
        _rpc_persist_chatbot_greeting,
    ),
    (
        "POST",
        "/api/v1/llm/uwu-greeting",
        legacy_greeting_rpc,
    ),
    (
        "GET",
        "/api/admin/token-usage/pricing-health",
        _pricing_health,
    ),
    ("GET", "/api/v1/admin/pricing-health", _pricing_health),
    ("POST", "/api/v1/admin/pricing-health/fix", _pricing_health_fix),
]

# D-04 known-dead client calls (owner decision pending): no server
# handler exists and none may be added silently. If one is ever
# implemented on purpose, move it into CLIENT_RPC_SPELLINGS above.
KNOWN_DEAD_SPELLINGS: list[tuple[str, str]] = [
    ("GET", "/api/v1/rooms/1/catch-up"),
    ("POST", "/api/v1/llm/proactive-trigger"),
]


class _AnonSocket:
    """Minimal unauthenticated WebSocket stand-in."""

    def __init__(self) -> None:
        self.query_params: dict[str, str] = {}
        self.headers: dict[str, str] = {}
        self.state = SimpleNamespace()


@pytest.mark.parametrize(("method", "path", "handler"), CLIENT_RPC_SPELLINGS)
def test_client_spelling_resolves(
    method: str, path: str, handler: Any
) -> None:
    """Every censused client spelling resolves to its handler."""
    found, _ = _find_rpc_handler(method, path)
    assert found is handler, f"{method} {path} -> {found!r}"


@pytest.mark.parametrize(("method", "path"), KNOWN_DEAD_SPELLINGS)
def test_known_dead_spelling_stays_404(method: str, path: str) -> None:
    """D-04 paths stay unregistered: registry miss + dispatch 404."""
    found, _ = _find_rpc_handler(method, path)
    assert found is None, f"{method} {path} unexpectedly resolves"
    ws: Any = _AnonSocket()
    result = asyncio.run(_dispatch_rpc(method, path, {}, ws))
    assert result["status"] == 404, result
