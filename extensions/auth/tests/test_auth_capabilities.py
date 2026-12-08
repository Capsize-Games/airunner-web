"""Tests for the public auth capabilities endpoint.

Covers the ``smtp_enabled`` flag ``ForgotPasswordPage`` reads before
showing the email form: ``false`` when SMTP is off (so the client can
direct the user to the recovery key / operator reset instead of
letting a bare 503 reach them), ``true`` when configured — and never
any credential material or account data.
"""

from __future__ import annotations

import importlib
from collections.abc import Generator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

_MODULES_TO_RESTORE = (
    "extensions.auth.server.email",
    "extensions.auth.server.auth_capabilities_routes",
)

_ENV_KEYS = (
    "AIRUNNER_SMTP_HOST",
    "AIRUNNER_SMTP_USER",
    "AIRUNNER_SMTP_PASSWORD",
)


@pytest.fixture(autouse=True)
def _restore_email_modules() -> Generator[None, None, None]:
    """Reload email modules back to real-env state after each test."""
    import os as _os

    saved = {_k: _os.environ.get(_k) for _k in _ENV_KEYS}
    yield
    for _key, _value in saved.items():
        if _value is None:
            _os.environ.pop(_key, None)
        else:
            _os.environ[_key] = _value
    for _mod_name in _MODULES_TO_RESTORE:
        importlib.reload(importlib.import_module(_mod_name))


def _capabilities_client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Build a minimal app serving only the capabilities router."""
    for _key in _ENV_KEYS:
        monkeypatch.delenv(_key, raising=False)
    import extensions.auth.server.email as email_mod

    importlib.reload(email_mod)
    from extensions.auth.server import auth_capabilities_routes
    importlib.reload(auth_capabilities_routes)

    from extensions.auth.server.limiter import limiter

    limiter.enabled = False
    app = FastAPI()
    app.include_router(
        auth_capabilities_routes.router,
        prefix="/api/v1/auth",
    )
    return TestClient(app)


def test_smtp_disabled_when_unconfigured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Without SMTP env vars the flag is ``false`` and the body
    carries no credential or account data."""
    client = _capabilities_client(monkeypatch)
    response = client.get("/api/v1/auth/capabilities")
    assert response.status_code == 200
    assert response.json() == {"smtp_enabled": False}


def test_smtp_enabled_when_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """With host/user/password set the flag is ``true``."""
    monkeypatch.setenv("AIRUNNER_SMTP_HOST", "mail.example.com")
    monkeypatch.setenv("AIRUNNER_SMTP_USER", "uwu")
    monkeypatch.setenv("AIRUNNER_SMTP_PASSWORD", "s3cret")
    import extensions.auth.server.email as email_mod

    importlib.reload(email_mod)
    from extensions.auth.server import auth_capabilities_routes
    importlib.reload(auth_capabilities_routes)

    from extensions.auth.server.limiter import limiter

    limiter.enabled = False
    app = FastAPI()
    app.include_router(
        auth_capabilities_routes.router,
        prefix="/api/v1/auth",
    )
    client = TestClient(app)
    response = client.get("/api/v1/auth/capabilities")
    assert response.status_code == 200
    body = response.json()
    assert body == {"smtp_enabled": True}
    for key in body:
        assert "secret" not in key.lower()
        assert "password" not in key.lower()
        assert "host" not in key.lower()
