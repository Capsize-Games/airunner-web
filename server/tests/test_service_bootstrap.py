"""Smoke tests for the service-owned daemon API bootstrap.

Verifies that the API server can be constructed and the FastAPI app
registers all expected routes without runtime model dependencies.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import ClassVar

# Ensure the services/src directory is on the path for
# the service-owned API imports.
_SERVICES_ROOT = Path(__file__).resolve().parents[1]
_PROJECT_ROOT = _SERVICES_ROOT.parent
_SERVICES_SRC = _PROJECT_ROOT / "services" / "src"

# Append paths (not prepend) to avoid shadowing site-packages.
# The services/src directory contains a 'requests/' package that would
# shadow the real requests library if placed earlier in sys.path.
_path_str = str(_SERVICES_SRC)
if _path_str not in sys.path:
    sys.path.append(_path_str)


class TestImportChain:
    """Verify that the service-owned API modules resolve."""

    def test_deleted_api_package_not_importable(self):
        """The removed top-level api package stays absent."""
        assert importlib.util.find_spec("airunner_api") is None

    def test_service_message_envelopes_are_self_owned(self):
        """Services resolve runtime envelope classes from their own module."""
        from airunner_engine.ipc.messages import (
            EnvelopeStatus as ServiceStatus,
        )
        from airunner_engine.runtimes.message_envelopes import (
            load_message_types,
        )

        assert ServiceStatus is load_message_types().EnvelopeStatus

    _SERVICE_API_IMPORTS: ClassVar[list[str]] = [
        "airunner_engine.api.server",
        "airunner_engine.api.routes.health",
        "airunner_engine.api.routes.art_websocket",
        "airunner_engine.api.routes.art_daemon_ws",
        "airunner_engine.api.routes.art_runtime",
        "airunner_engine.api.routes.llm_stream_routes",
        "airunner_engine.api.routes.llm_runtime",
        "airunner_engine.api.routes.llm_settings_presets",
        "airunner_engine.api.routes.tts",
        "airunner_engine.api.routes.daemon",
        "airunner_engine.api.routes.events",
        "airunner_engine.api.routes.canvas_document",
        "airunner_engine.api.routes.hardware",
        "airunner_engine.api.routes.geolocation",
    ]

    def test_import_service_api_server(self):
        """The service-owned API server module resolves."""
        importlib.import_module("airunner_engine.api.server")

    def test_import_service_api_routes(self):
        """Every service-owned API route module resolves."""
        for path in self._SERVICE_API_IMPORTS:
            importlib.import_module(path)


EXPECTED_ROUTE_PREFIXES = [
    "/api/v1/health",
    "/api/v1/llm",
    "/api/v1/art",
    "/api/v1/tts",
    "/api/v1/daemon",
    "/api/v1/events",
    "/api/v1/canvas",
]


def _registered_paths(routes, prefix: str = "") -> set[str]:
    """Return every registered path, descending into included routers.

    Reading ``app.routes`` directly stopped working in FastAPI 0.137:
    ``include_router`` no longer flattens a router's routes into the
    app, it appends one opaque ``_IncludedRouter`` wrapper per call and
    resolves paths at request time. The old check therefore saw only
    FastAPI's four built-ins and reported every prefix as missing —
    which looks exactly like an app with no routes registered at all,
    rather than like a changed representation.

    ``app.openapi()`` is not enough on its own either: WebSocket routes
    do not appear in an OpenAPI schema, and three of the expected
    prefixes are WS-only.
    """
    found: set[str] = set()
    for route in routes:
        if type(route).__name__ == "_IncludedRouter":
            context = getattr(route, "include_context", None)
            sub = getattr(route, "original_router", None)
            if sub is None:
                continue
            found |= _registered_paths(
                sub.routes, prefix + (getattr(context, "prefix", "") or "")
            )
            continue
        path = getattr(route, "path", None)
        if path:
            found.add(prefix + path)
    return found


class TestFastAPIAppConstruction:
    """Verify that the FastAPI application can be constructed."""

    def test_create_app_returns_fastapi_instance(self):
        """create_app() returns a FastAPI application."""
        from airunner_engine.api.server import create_app

        app = create_app(
            allowed_origins=["http://localhost"],
            enable_cors=True,
        )
        assert app is not None
        assert app.title == "AI Runner API"

    def test_all_expected_routes_registered(self):
        """The FastAPI app registers all expected route prefixes."""
        from airunner_engine.api.server import create_app

        app = create_app(
            allowed_origins=["http://localhost"],
            enable_cors=True,
        )
        routes = _registered_paths(app.routes)

        for prefix in EXPECTED_ROUTE_PREFIXES:
            found = any(route.startswith(prefix) for route in routes)
            assert (
                found
            ), f"Route prefix {prefix} not found in {sorted(routes)}"

    def test_root_endpoint(self, monkeypatch):
        """The root endpoint returns service info."""
        from airunner_engine.api.server import create_app
        from fastapi.testclient import TestClient

        monkeypatch.setenv("AIRUNNER_INSECURE_NO_AUTH", "1")
        app = create_app(
            allowed_origins=["http://localhost"],
            enable_cors=True,
        )
        client = TestClient(app)
        # The root endpoint is the health check
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        body = response.json()
        assert "status" in body
