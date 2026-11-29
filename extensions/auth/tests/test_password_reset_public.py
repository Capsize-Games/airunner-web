"""Password recovery must work without an existing login session."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from extensions.auth.server.middleware import register


@pytest.mark.parametrize("action", ["request", "confirm"])
def test_reset_routes_reach_handler_without_login(action):
    app = FastAPI()
    path = f"/api/v1/auth/password-reset/{action}"

    @app.post(path)
    async def reset_handler():
        return {"reached": True}

    register(app)
    with TestClient(app) as client:
        response = client.post(path)
    assert response.status_code == 200
    assert response.json() == {"reached": True}


def test_password_change_still_requires_login():
    app = FastAPI()
    register(app)
    with TestClient(app) as client:
        response = client.post("/api/v1/auth/change-password")
    assert response.status_code == 401


def test_unconfigured_mail_reports_unavailable_without_login(monkeypatch):
    from extensions.auth.server import email
    from extensions.auth.server.routes import router

    monkeypatch.setattr(email, "SMTP_CONFIGURED", False)
    app = FastAPI()
    app.include_router(router, prefix="/api/v1/auth")
    register(app)
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/auth/password-reset/request",
            json={"email": "unregistered@example.invalid"},
        )
    assert response.status_code == 503
    assert "unavailable on this server" in response.json()["detail"]
