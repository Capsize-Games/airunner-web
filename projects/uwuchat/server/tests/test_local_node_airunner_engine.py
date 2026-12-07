"""Tests for Capsize-Games/airunner engine setup on UwUChat Local Node."""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from extensions.auth.server.dependencies import require_auth
from projects.uwuchat.local_node import model_routes
from projects.uwuchat.local_node.airunner_probe import (
    airunner_v1_base,
    discover_loopback_token,
    list_airunner_models,
)
from projects.uwuchat.local_node.model_probe import CODE_BAD_REPLY, ProbeError
from projects.uwuchat.local_node.config import resolve_config
from projects.uwuchat.local_node.llm_backend import resolve_llm_backend
from projects.uwuchat.local_node.model_settings import (
    PROVIDER_AIRUNNER,
    PROVIDER_OPENROUTER,
    ModelSettings,
    load_settings,
    save_settings,
)

_BASE = "/api/v1/uwuchat/local-model"
_EXPECTED_TOKEN = "test-airunner-loopback-token"


class _AirunnerStubHandler(BaseHTTPRequestHandler):
    """Serve an authenticated OpenAI-compatible /v1/models endpoint."""

    def do_GET(self) -> None:
        if self.path.startswith("/redirect"):
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest")
            self.end_headers()
            return
        token = self.headers.get("X-AIRunner-Token", "")
        if token != _EXPECTED_TOKEN:
            self.send_response(401)
            self.end_headers()
            return
        body = json.dumps(
            {"object": "list", "data": [{"id": "airunner"}]}
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        """Stay quiet during tests."""


@pytest.fixture()
def airunner_url() -> Iterator[str]:
    """Run an authenticated AI Runner stub on an ephemeral loopback port."""
    server = HTTPServer(("127.0.0.1", 0), _AirunnerStubHandler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        thread.join(timeout=5)


@pytest.fixture(autouse=True)
def _offline(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Engage offline gate and isolate AIRUNNER_BASE_PATH."""
    monkeypatch.setenv("AIRUNNER_OFFLINE_MODE", "1")
    monkeypatch.setenv("AIRUNNER_BASE_PATH", str(tmp_path / "ar-home"))
    for name in (
        "UWUCHAT_LOCAL_NODE_AIRUNNER_BASE_URL",
        "UWUCHAT_LOCAL_NODE_LLM_BASE_URL",
        "UWUCHAT_LOCAL_NODE_OPENROUTER_API_KEY",
        "UWUCHAT_LOCAL_NODE_OLLAMA_BASE_URL",
    ):
        monkeypatch.delenv(name, raising=False)


def _client(tmp_path: Path) -> TestClient:
    app = FastAPI()
    app.include_router(model_routes.router, prefix=_BASE)
    app.dependency_overrides[require_auth] = lambda: 1
    app.state.local_node_config = resolve_config(
        data_dir=tmp_path, environ={}
    )
    return TestClient(app)


def test_probe_airunner_auto_discovers_loopback_token(
    tmp_path: Path, airunner_url: str
) -> None:
    """Probing local AI Runner succeeds using the 0600 loopback token."""
    tok_path = tmp_path / "ar-home" / "config" / "loopback_token"
    tok_path.parent.mkdir(parents=True)
    tok_path.write_text(_EXPECTED_TOKEN, encoding="utf-8")
    assert discover_loopback_token() == _EXPECTED_TOKEN

    client = _client(tmp_path)
    resp = client.post(
        f"{_BASE}/probe-airunner", json={"base_url": airunner_url}
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["models"] == ["airunner"]
    assert data["has_loopback_token"] is True


def test_probe_airunner_reports_auth_required_without_token(
    tmp_path: Path, airunner_url: str
) -> None:
    """Probing without a valid token returns typed auth_required code."""
    client = _client(tmp_path)
    resp = client.post(
        f"{_BASE}/probe-airunner", json={"base_url": airunner_url}
    )
    assert resp.status_code == 200
    assert resp.json()["ok"] is False
    assert resp.json()["code"] == "auth_required"


def test_save_airunner_choice_and_resolve_backend(
    tmp_path: Path, airunner_url: str
) -> None:
    """Saving airunner normalizes /v1, stores choice, and resolves OpenAI."""
    client = _client(tmp_path)
    resp = client.put(
        _BASE,
        json={
            "provider": PROVIDER_AIRUNNER,
            "model": "",
            "base_url": airunner_url,
            "api_key": _EXPECTED_TOKEN,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["provider"] == PROVIDER_AIRUNNER
    assert body["model"] == "airunner"
    assert body["base_url"] == airunner_v1_base(airunner_url)
    assert body["configured"] is True

    saved = load_settings(tmp_path)
    backend = resolve_llm_backend({}, saved)
    assert backend is not None
    assert backend.provider == "openai"
    assert backend.model == "airunner"
    assert backend.api_key == _EXPECTED_TOKEN


def test_probe_airunner_rejects_redirects(airunner_url: str) -> None:
    """Local AI Runner probe refuses HTTP redirects to prevent SSRF."""
    with pytest.raises(ProbeError) as exc_info:
        list_airunner_models(f"{airunner_url}/redirect/v1", api_key=_EXPECTED_TOKEN)
    assert exc_info.value.code == CODE_BAD_REPLY
    assert ModelSettings(provider=PROVIDER_AIRUNNER).configured is True


def test_switching_from_openrouter_does_not_leak_key_to_airunner(
    tmp_path: Path, airunner_url: str
) -> None:
    """Switching providers with blank api_key must not reuse old OpenRouter key."""
    save_settings(
        tmp_path,
        ModelSettings(
            provider=PROVIDER_OPENROUTER,
            model="google/gemini-2.5-flash",
            base_url="",
            api_key="sk-or-secret-key",
        ),
    )
    tok_path = tmp_path / "ar-home" / "config" / "loopback_token"
    tok_path.parent.mkdir(parents=True)
    tok_path.write_text(_EXPECTED_TOKEN, encoding="utf-8")

    client = _client(tmp_path)
    resp = client.put(
        _BASE,
        json={
            "provider": PROVIDER_AIRUNNER,
            "model": "",
            "base_url": airunner_url,
            "api_key": "",
        },
    )
    assert resp.status_code == 200, resp.text
    saved = load_settings(tmp_path)
    assert saved.provider == PROVIDER_AIRUNNER
    assert saved.api_key == ""
    backend = resolve_llm_backend({}, saved)
    assert backend is not None
    assert backend.api_key == _EXPECTED_TOKEN


def test_probe_airunner_rejects_redirects(airunner_url: str) -> None:
    """Local AI Runner probe refuses HTTP redirects to prevent SSRF."""
    with pytest.raises(ProbeError) as exc_info:
        list_airunner_models(f"{airunner_url}/redirect/v1", api_key=_EXPECTED_TOKEN)
    assert exc_info.value.code == CODE_BAD_REPLY
