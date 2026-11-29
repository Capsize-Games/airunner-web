"""Model selection must reject callers without a middleware identity."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from airunner_engine.api.routes.llm_http_routes import router


@pytest.mark.parametrize("method,path,body", [
    ("GET", "/models", None),
    ("POST", "/model", {"model": ""}),
])
def test_model_routes_require_identity(method, path, body) -> None:
    """Even an isolated router mount fails closed before model handling."""
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        response = client.request(method, path, json=body)
    assert response.status_code == 401


def test_model_selection_accepts_middleware_identity() -> None:
    """Authenticated selection still reaches the existing service."""
    app = FastAPI()

    @app.middleware("http")
    async def identity(request, call_next):
        request.state.account_id = 7
        return await call_next(request)

    app.include_router(router)
    with patch(
        "airunner_engine.llm.chat_model_selection.select_chat_model",
        return_value="",
    ) as select, TestClient(app) as client:
        response = client.post("/model", json={"model": ""})
    assert response.status_code == 200
    select.assert_called_once_with("")
