"""Unit tests for generic ``POST /api/v1/auth/unlock`` (#23)."""

from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace

from airunner_engine.api.server_middleware import LOCKED_SESSION_PATHS
from airunner_engine.api.server_routes_specs import _FRAMEWORK_SPECS
from airunner_engine.utils.crypto.dek_cache import cache_evict, cache_get
from airunner_engine.utils.crypto.user_envelope import (
    DEFAULT_KDF_PARAMS,
    derive_kek,
    encode_salt,
    generate_dek,
    generate_kdf_salt,
    wrap_dek,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient

from extensions.auth.server import unlock_routes
from extensions.auth.server.jwt import decode_token
from extensions.auth.server.limiter import limiter
from extensions.auth.server.passwords import hash_password


def _make_account(
    password: str = "correct horse battery staple",
    *,
    account_id: int = 11,
    has_envelope: bool = True,
    is_active: bool = True,
) -> tuple[SimpleNamespace, bytes]:
    """Create a synthetic Account row with a wrapped DEK."""
    salt = generate_kdf_salt()
    dek = generate_dek()
    wrapped = (
        wrap_dek(dek, derive_kek(password, salt)) if has_envelope else None
    )
    account = SimpleNamespace(
        id=account_id,
        tenant_schema="tenant_test_11",
        token_version=2,
        password_hash=hash_password(password),
        wrapped_dek=wrapped,
        dek_kdf_salt=encode_salt(salt) if has_envelope else None,
        dek_kdf_params=dict(DEFAULT_KDF_PARAMS),
        is_active=is_active,
        deleted=False,
        is_suspended=False,
        is_banned=False,
    )
    return account, dek


def _client(monkeypatch, account: SimpleNamespace | None) -> TestClient:
    """Build an isolated TestClient with mocked session + auth dependency."""
    class _Query:
        def filter_by(self, **_kw):
            return self

        def with_for_update(self):
            return self

        def first(self):
            return account

    class _Session:
        def query(self, _model):
            return _Query()

    @contextmanager
    def _fake_session():
        yield _Session()

    monkeypatch.setattr(unlock_routes, "public_session", _fake_session)
    limiter.enabled = False
    app = FastAPI()
    app.state.limiter = limiter
    app.include_router(unlock_routes.router, prefix="/api/v1/auth")
    app.dependency_overrides[unlock_routes.require_auth] = lambda: 11
    return TestClient(app)


def test_unlock_route_registered_and_whitelisted() -> None:
    """Endpoint is mounted in specs and allowed while session-locked."""
    assert "/api/v1/auth/unlock" in LOCKED_SESSION_PATHS
    specs = {spec[0]: spec for spec in _FRAMEWORK_SPECS}
    assert "auth_unlock" in specs
    assert specs["auth_unlock"][1] == "extensions.auth.server.unlock_routes"


def test_unlock_happy_unwraps_dek_and_returns_tokens(monkeypatch) -> None:
    """Valid password unwraps DEK into cache and issues unlocked tokens."""
    cache_evict(11)
    account, dek = _make_account("s3cret-passphrase")
    monkeypatch.setattr(
        unlock_routes, "_uses_client_keys", lambda _s, _i: False
    )
    client = _client(monkeypatch, account)
    resp = client.post(
        "/api/v1/auth/unlock",
        json={"current_password": "s3cret-passphrase"},
    )
    assert resp.status_code == 200
    assert resp.headers.get("cache-control") == "no-store"
    body = resp.json()
    assert body["unlocked"] is True
    assert cache_get(11) == dek
    payload = decode_token(body["access_token"], expected_type="access")
    assert payload is not None
    assert payload["dek_unlocked"] is True
    cache_evict(11)


def test_unlock_sad_wrong_password_and_missing_envelope(monkeypatch) -> None:
    """Wrong password returns 400; missing envelope returns 409."""
    cache_evict(11)
    account, _ = _make_account("s3cret-passphrase")
    monkeypatch.setattr(
        unlock_routes, "_uses_client_keys", lambda _s, _i: False
    )
    client = _client(monkeypatch, account)
    bad = client.post(
        "/api/v1/auth/unlock", json={"current_password": "wrong"}
    )
    assert bad.status_code == 400
    assert cache_get(11) is None

    no_env, _ = _make_account("s3cret-passphrase", has_envelope=False)
    client_no_env = _client(monkeypatch, no_env)
    missing = client_no_env.post(
        "/api/v1/auth/unlock", json={"current_password": "s3cret-passphrase"}
    )
    assert missing.status_code == 409


def test_unlock_bad_rejects_a3_client_keys_and_unauth(monkeypatch) -> None:
    """A3 client-keys accounts return 409; missing auth returns 401."""
    cache_evict(11)
    account, _ = _make_account("login-password")
    monkeypatch.setattr(
        unlock_routes, "_uses_client_keys", lambda _s, _i: True
    )
    client = _client(monkeypatch, account)
    resp = client.post(
        "/api/v1/auth/unlock",
        json={"current_password": "login-password"},
    )
    assert resp.status_code == 409
    assert "/api/v1/auth/capsize/unlock" in resp.json()["detail"]
    assert cache_get(11) is None

    app = FastAPI()
    app.state.limiter = limiter
    app.include_router(unlock_routes.router, prefix="/api/v1/auth")
    unauth = TestClient(app).post(
        "/api/v1/auth/unlock", json={"current_password": "anything"}
    )
    assert unauth.status_code == 401
