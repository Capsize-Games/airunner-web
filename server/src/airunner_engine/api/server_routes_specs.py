"""Engine route spec table for :mod:`airunner_engine.api.server_routes`.

Engine routes only. A product or other extension contributes its own
through ``ExtensionConfig.route_specs`` — see
``plans/repo-separation.md`` phase 1.
"""

from __future__ import annotations

_FRAMEWORK_SPECS = [
    ("health", "airunner_engine.api.routes.health", {}, []),
    (
        "health_v1",
        "airunner_engine.api.routes.health",
        {"prefix": "/api/v1", "tags": ["health"]},
        ["health"],
    ),
    (
        "events",
        "airunner_engine.api.routes",
        {"prefix": "/api/v1", "tags": ["events"]},
        [],
        "_events_router",
    ),
    (
        "art_ws",
        "airunner_engine.api.routes.art_websocket",
        {"prefix": "/api/v1/art", "tags": ["art"]},
        [],
    ),
    (
        "art_daemon_ws",
        "airunner_engine.api.routes.art_daemon_ws",
        {"prefix": "/api/v1/art", "tags": ["art"]},
        [],
    ),
    (
        "llm_ws",
        "airunner_engine.api.routes.llm_stream_routes",
        {"prefix": "/api/v1/llm", "tags": ["llm"]},
        [],
    ),
    (
        "llm_http",
        "airunner_engine.api.routes.llm_http_routes",
        {"prefix": "/api/v1/llm", "tags": ["llm"]},
        [],
    ),
    (
        "tts",
        "airunner_engine.api.routes.tts",
        {"prefix": "/api/v1/tts", "tags": ["tts"]},
        [],
    ),
    (
        "hardware",
        "airunner_engine.api.routes.hardware",
        {"prefix": "/api/v1/daemon", "tags": ["daemon"]},
        [],
    ),
    (
        "geolocation",
        "airunner_engine.api.routes.geolocation",
        {"prefix": "/api/v1/daemon", "tags": ["daemon"]},
        [],
    ),
    (
        "canvas",
        "airunner_engine.api.routes.canvas_document",
        {"prefix": "/api/v1/canvas", "tags": ["canvas"]},
        [],
    ),
    (
        "images",
        "airunner_engine.api.routes.images",
        {"prefix": "/api/v1/images", "tags": ["images"]},
        [],
    ),
    (
        "admin_health",
        "airunner_engine.api.routes.admin_health_routes",
        {"prefix": "/api/v1/admin", "tags": ["admin"]},
        [],
    ),
    (
        "admin_celery",
        "airunner_engine.api.routes.admin_celery_routes",
        {"prefix": "/api/v1/admin", "tags": ["admin"]},
        [],
    ),
    (
        "call_chain",
        "airunner_engine.api.routes.call_chain_routes",
        {"prefix": "/api/v1/admin", "tags": ["admin"]},
        [],
    ),
    (
        "auth_oauth_capabilities",
        "extensions.auth.server.oauth_capabilities_routes",
        {"prefix": "/api/v1/auth", "tags": ["oauth"]},
        [],
    ),
    (
        "auth_capabilities",
        "extensions.auth.server.auth_capabilities_routes",
        {"prefix": "/api/v1/auth", "tags": ["auth"]},
        [],
    ),
    (
        "auth_unlock",
        "extensions.auth.server.unlock_routes",
        {"prefix": "/api/v1/auth", "tags": ["auth"]},
        [],
    ),
    (
        "auth_stripe",
        "extensions.auth.server.stripe_routes",
        {"prefix": "/api/v1/auth/stripe", "tags": ["stripe"]},
        [],
    ),
    (
        "auth_promotions",
        "extensions.auth.server.promotion_routes",
        {"prefix": "/api/v1/auth", "tags": ["promotions"]},
        [],
    ),
    (
        "auth_data_export",
        "extensions.auth.server.data_export_routes",
        {"prefix": "/api/v1/auth", "tags": ["data-export"]},
        [],
    ),
]

_ROUTE_SPECS = _FRAMEWORK_SPECS
