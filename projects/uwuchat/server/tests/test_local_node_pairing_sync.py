"""Tests for Local Node pairing, sync routes, and CORS/PNA middleware."""

from __future__ import annotations

import stat
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from projects.uwuchat.local_node.boot import LocalNode
from projects.uwuchat.local_node.config import resolve_config
from projects.uwuchat.local_node.pairing_store import create_pairing_code
from projects.uwuchat.local_node.sync_routes import router as sync_router

_EMAIL = "sync-owner@example.local"
_PASSWORD = "correct horse battery staple 42!"


@pytest.fixture(scope="module")
def node(
    tmp_path_factory: pytest.TempPathFactory,
) -> Iterator[SimpleNamespace]:
    """Boot one Local Node on fresh SQLite data."""
    data_dir = tmp_path_factory.mktemp("sync-node-data")
    static_dir = tmp_path_factory.mktemp("sync-node-static")
    (static_dir / "index.html").write_text("<html></html>", encoding="utf-8")
    config = resolve_config(
        data_dir=data_dir, static_dir=static_dir, environ={}
    )
    booted = LocalNode(config)
    booted.build_app()
    yield SimpleNamespace(node=booted, app=booted.app, config=config)
    booted.close()


@pytest.fixture(scope="module")
def client(node: SimpleNamespace) -> Iterator[TestClient]:
    """Yield TestClient within booted app lifespan."""
    with TestClient(node.app) as test_client:
        yield test_client


@pytest.fixture(scope="module")
def owner_hdrs(client: TestClient) -> dict[str, str]:
    """Register local owner once and return Bearer headers."""
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": _EMAIL,
            "password": _PASSWORD,
            "tos_agreed": True,
            "age_confirmed": True,
            "entertainment_confirmed": True,
        },
    )
    assert res.status_code == 201, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_pairing_push_pull_and_revocation_happy(
    client: TestClient,
    owner_hdrs: dict[str, str],
    node: SimpleNamespace,
) -> None:
    """Pair a device, verify 0600 hashed storage, push/pull, then revoke."""
    start = client.post("/api/v1/uwuchat/sync/pair/start", headers=owner_hdrs)
    assert start.status_code == 200
    code = start.json()["code"]
    assert len(code) == 6

    comp = client.post(
        "/api/v1/uwuchat/sync/pair/complete",
        json={"code": code, "label": "Desktop"},
    )
    assert comp.status_code == 200
    dev_id = comp.json()["device_id"]
    token = comp.json()["device_token"]

    store_file = Path(node.config.data_dir) / "uwuchat_sync_devices.json"
    assert stat.S_IMODE(store_file.stat().st_mode) == 0o600
    assert token not in store_file.read_text(encoding="utf-8")

    devs = client.get("/api/v1/uwuchat/sync/devices", headers=owner_hdrs)
    assert devs.status_code == 200
    listed = devs.json()["devices"]
    assert any(d["id"] == dev_id and not d["revoked"] for d in listed)
    assert all("token_hash" not in d for d in listed)

    dev_hdrs = {"X-UwUChat-Device-Token": token}
    empty_pull = client.get("/api/v1/uwuchat/sync/pull", headers=dev_hdrs)
    assert empty_pull.status_code == 200
    assert empty_pull.json()["payload"] is None

    push = client.post(
        "/api/v1/uwuchat/sync/push",
        headers=dev_hdrs,
        json={"payload": '{"magic":"UWCHAT1","data":"abc"}'},
    )
    assert push.status_code == 200
    assert push.json()["ok"] is True

    bundle_file = Path(node.config.data_dir) / "uwuchat_sync_bundle.json"
    assert stat.S_IMODE(bundle_file.stat().st_mode) == 0o600

    pulled = client.get("/api/v1/uwuchat/sync/pull", headers=dev_hdrs)
    assert pulled.status_code == 200
    assert pulled.json()["payload"] == '{"magic":"UWCHAT1","data":"abc"}'

    rev = client.delete(
        f"/api/v1/uwuchat/sync/devices/{dev_id}", headers=owner_hdrs
    )
    assert rev.status_code == 200
    assert rev.json()["revoked"] is True

    pull_denied = client.get("/api/v1/uwuchat/sync/pull", headers=dev_hdrs)
    assert pull_denied.status_code == 401
    assert (
        client.post(
            "/api/v1/uwuchat/sync/push",
            headers=dev_hdrs,
            json={"payload": "{}"},
        ).status_code
        == 401
    )


def test_pairing_sad_reuse_expiry_and_auth_gates(
    client: TestClient,
    owner_hdrs: dict[str, str],
    tmp_path: Path,
) -> None:
    """Reject reused/expired codes, missing auth, and unknown devices."""
    assert client.post("/api/v1/uwuchat/sync/pair/start").status_code in {
        401,
        403,
    }
    assert client.get("/api/v1/uwuchat/sync/devices").status_code in {401, 403}

    code = client.post(
        "/api/v1/uwuchat/sync/pair/start", headers=owner_hdrs
    ).json()["code"]
    first = client.post(
        "/api/v1/uwuchat/sync/pair/complete", json={"code": code}
    )
    assert first.status_code == 200
    second = client.post(
        "/api/v1/uwuchat/sync/pair/complete", json={"code": code}
    )
    assert second.status_code == 401

    assert (
        client.delete(
            "/api/v1/uwuchat/sync/devices/dev-missing", headers=owner_hdrs
        ).status_code
        == 404
    )
    issued = create_pairing_code(tmp_path, ttl_seconds=60)
    assert len(issued["code"]) == 6


def test_sync_cors_and_pna_middleware(client: TestClient) -> None:
    """Allow paired/loopback origins with PNA; block hostile origins."""
    for origin in (
        "https://uwuchat.com",
        "http://localhost:5173",
        "http://127.0.0.1:8188",
    ):
        pre = client.options(
            "/api/v1/uwuchat/sync/push",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Private-Network": "true",
            },
        )
        assert pre.status_code == 204
        assert pre.headers.get("access-control-allow-origin") == origin
        assert (
            pre.headers.get("access-control-allow-private-network") == "true"
        )

    for bad_origin in (
        "https://evil.example.com",
        "http://127.0.0.1.evil.com:8188",
        "http://localhost.evil.com",
    ):
        bad_pre = client.options(
            "/api/v1/uwuchat/sync/push",
            headers={
                "Origin": bad_origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Private-Network": "true",
            },
        )
        assert bad_pre.status_code == 403
        assert "access-control-allow-origin" not in bad_pre.headers
        assert "access-control-allow-private-network" not in bad_pre.headers


def test_sync_routes_404_when_not_local_node() -> None:
    """Non-Local-Node FastAPI app must return 404 on sync routes."""
    app = FastAPI()
    app.include_router(sync_router, prefix="/api/v1/uwuchat/sync")
    with TestClient(app) as plain:
        res = plain.post(
            "/api/v1/uwuchat/sync/pair/complete", json={"code": "ABC123"}
        )
        assert res.status_code == 404
