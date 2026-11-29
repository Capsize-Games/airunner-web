"""Dispatcher-level tests for WS-RPC path aliases (D1 D-02/D-03).

Every probe goes through ``_dispatch_rpc`` — the exact function the
``/api/v1/events`` socket calls — so a non-404 result proves the
spelling reached a handler, not just that a pattern exists. An
anonymous socket stops at each handler's first guard (400 for a
missing body, 403 for the superuser gate) without touching the DB.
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


class _AnonSocket:
    """Minimal unauthenticated WebSocket stand-in."""

    def __init__(self) -> None:
        self.query_params: dict[str, str] = {}
        self.headers: dict[str, str] = {}
        self.state = SimpleNamespace()


def _dispatch(method: str, path: str) -> dict[str, Any]:
    """Dispatch one anonymous RPC call with an empty body."""
    ws: Any = _AnonSocket()
    return asyncio.run(_dispatch_rpc(method, path, {}, ws))


@pytest.mark.parametrize(
    "path",
    ["/api/v1/llm/chatbot-greeting", "/api/v1/llm/uwu-greeting"],
)
def test_greeting_spellings_reach_handler(path: str) -> None:
    """Both greeting spellings hit the handler's body guard (400)."""
    result = _dispatch("POST", path)
    assert result["status"] == 400, result
    assert "chatbot_id and greeting required" in str(result["body"])


def test_greeting_spellings_share_one_handler() -> None:
    """The product spelling aliases the same function, not a fork."""
    assert legacy_greeting_rpc is _rpc_persist_chatbot_greeting
    old, _ = _find_rpc_handler("POST", "/api/v1/llm/chatbot-greeting")
    new, _ = _find_rpc_handler("POST", "/api/v1/llm/uwu-greeting")
    assert old is _rpc_persist_chatbot_greeting
    assert new is _rpc_persist_chatbot_greeting


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/admin/token-usage/pricing-health"),
        ("GET", "/api/v1/admin/pricing-health"),
        ("POST", "/api/v1/admin/pricing-health/fix"),
    ],
)
def test_pricing_spellings_reach_superuser_gate(
    method: str, path: str
) -> None:
    """Each pricing spelling reaches the 403 gate, never a 404."""
    result = _dispatch(method, path)
    assert result["status"] == 403, result
    assert result["body"] == {"error": "Superuser required"}


def test_pricing_spellings_resolve_to_handlers() -> None:
    """Client spellings resolve to the pricing handler functions."""
    old, _ = _find_rpc_handler("GET", "/api/admin/token-usage/pricing-health")
    new, _ = _find_rpc_handler("GET", "/api/v1/admin/pricing-health")
    fix, _ = _find_rpc_handler("POST", "/api/v1/admin/pricing-health/fix")
    assert old is _pricing_health
    assert new is _pricing_health
    assert fix is _pricing_health_fix


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("POST", "/api/v1/llm/greeting"),
        ("GET", "/api/v1/admin/pricing_health"),
        ("POST", "/api/v1/admin/pricing-health/fixx"),
    ],
)
def test_unregistered_spellings_still_404(method: str, path: str) -> None:
    """Near-miss spellings keep the dispatcher's 404 envelope."""
    result = _dispatch(method, path)
    assert result["status"] == 404, result
