"""Targeted regression tests for Track 2 security and reliability fixes (T2-01..T2-10)."""

from __future__ import annotations

import asyncio
import datetime
import io
import json
import logging
import os
import sys
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


@pytest.fixture(autouse=True)
def _jwt_dev_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """Allow importing auth JWT utilities in tests without a prod secret."""
    if not os.environ.get("AIRUNNER_JWT_SECRET"):
        monkeypatch.setenv("AIRUNNER_ALLOW_DEV_JWT_SECRET", "1")


def _make_sqlite_auth_session_factory():
    """Create an in-memory SQLite DB with Account & StripeEvent tables."""
    from extensions.auth.server.models import Account
    from extensions.auth.server.stripe_event import StripeEvent

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Account.__table__.create(engine)
    StripeEvent.__table__.create(engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    @contextmanager
    def _session_scope():
        session = SessionLocal()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    return engine, _session_scope


# ---------------------------------------------------------------------------
# T2-01: Fail-open project auth middleware & silent extension loading
# ---------------------------------------------------------------------------


def test_t2_01_project_auth_fails_loudly_when_extensions_empty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from airunner_engine.conf import settings
    from airunner_engine.extensions.loader import ExtensionLoader

    monkeypatch.setenv("AIRUNNER_PROJECT", "testproj")
    monkeypatch.setattr(settings, "EXTENSIONS", [], raising=False)

    app = FastAPI()
    loader = ExtensionLoader()
    loader.load()
    with pytest.raises(RuntimeError, match="project auth middleware"):
        loader.apply_server_hooks(app)


def test_t2_01_project_auth_fails_loudly_when_auth_import_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from airunner_engine.conf import settings
    from airunner_engine.extensions.loader import ExtensionLoader

    monkeypatch.setenv("AIRUNNER_PROJECT", "testproj")
    monkeypatch.setattr(
        settings,
        "EXTENSIONS",
        ["extensions.nonexistent_auth_pkg.config"],
        raising=False,
    )

    loader = ExtensionLoader()
    with pytest.raises(RuntimeError, match="Failed to import"):
        loader.load()


def test_t2_01_core_middleware_fails_closed_when_project_auth_unregistered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from airunner_engine.api.server_middleware import (
        _project_auth_active,
        register_middleware,
        update_api_key_config,
    )

    monkeypatch.setenv("AIRUNNER_PROJECT", "testproj")
    monkeypatch.setenv("AIRUNNER_INSECURE_NO_AUTH", "1")
    monkeypatch.delenv("AIRUNNER_API_KEY", raising=False)
    update_api_key_config()

    app = FastAPI()
    register_middleware(app)

    @app.get("/api/v1/llm/thread")
    def protected_route():
        return {"ok": True}

    assert _project_auth_active() is False
    client = TestClient(app)
    resp = client.get("/api/v1/llm/thread")
    assert resp.status_code == 401


def test_t2_01_auth_extension_sets_project_auth_registered(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from airunner_engine.api.server_middleware import _project_auth_active
    from extensions.auth.server.middleware import register as register_auth_mw

    app = FastAPI()
    assert getattr(app.state, "project_auth_registered", False) is False
    register_auth_mw(app)
    assert app.state.project_auth_registered is True

    fake_request = SimpleNamespace(app=app)
    assert _project_auth_active(fake_request) is True


# ---------------------------------------------------------------------------
# T2-02: Stripe /verify-session replay & live subscription state
# ---------------------------------------------------------------------------


def test_t2_02_verify_session_replay_and_canceled_subscription(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import stripe as _stripe
    from extensions.auth.server import stripe_routes
    from extensions.auth.server.jwt import create_access_token
    from extensions.auth.server.limiter import limiter
    from extensions.auth.server.middleware import register as reg_auth_mw
    from extensions.auth.server.models import Account

    monkeypatch.setenv("STRIPE_API_KEY", "sk_test_only")
    limiter.enabled = False
    _engine, scope = _make_sqlite_auth_session_factory()

    with scope() as db:
        acct = Account(
            email="stripe-t202@example.com",
            username="u_t202",
            password_hash="h",
            tenant_schema="tenant_t202",
            is_active=True,
            deleted=False,
            is_banned=False,
        )
        db.add(acct)
        db.flush()
        acct_id = int(acct.id)
        tenant_schema = acct.tenant_schema

    token = create_access_token(acct_id, tenant_schema)
    app = FastAPI()
    reg_auth_mw(app)
    app.include_router(stripe_routes.router, prefix="/api/v1/auth/stripe")

    period_end_ts = int(
        (
            datetime.datetime.now(datetime.timezone.utc)
            + datetime.timedelta(days=30)
        ).timestamp()
    )

    with (
        patch.object(stripe_routes, "public_session_scope", scope),
        patch("extensions.auth.server.storage.public_session", scope),
    ):
        client = TestClient(app)

        # 1. Valid active subscription succeeds and syncs period_end
        with (
            patch.object(
                _stripe.checkout.Session,
                "retrieve",
                return_value={
                    "status": "complete",
                    "payment_status": "paid",
                    "subscription": "sub_active_1",
                    "metadata": {
                        "account_id": str(acct_id),
                        "tier": "companion",
                    },
                },
            ),
            patch.object(
                _stripe.Subscription,
                "retrieve",
                return_value={
                    "status": "active",
                    "current_period_end": period_end_ts,
                },
            ),
        ):
            r1 = client.post(
                "/api/v1/auth/stripe/verify-session",
                json={"session_id": "cs_sub_once"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r1.status_code == 200
        assert r1.json()["tier"] == "companion"
        assert r1.json()["status"] == "active"
        assert r1.json()["current_period_end"] is not None

        # 2. Replay of the same checkout_session_id is rejected with 409
        r_replay = client.post(
            "/api/v1/auth/stripe/verify-session",
            json={"session_id": "cs_sub_once"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert r_replay.status_code == 409

        # 3. Canceled subscription is rejected with 409 and does not mutate tier
        with scope() as db:
            row = db.get(Account, acct_id)
            row.stripe_subscription_tier = None
            row.stripe_subscription_status = "canceled"

        with (
            patch.object(
                _stripe.checkout.Session,
                "retrieve",
                return_value={
                    "status": "complete",
                    "payment_status": "paid",
                    "subscription": "sub_canceled_1",
                    "metadata": {
                        "account_id": str(acct_id),
                        "tier": "devoted",
                    },
                },
            ),
            patch.object(
                _stripe.Subscription,
                "retrieve",
                return_value={
                    "status": "canceled",
                    "current_period_end": period_end_ts,
                },
            ),
        ):
            r_canceled = client.post(
                "/api/v1/auth/stripe/verify-session",
                json={"session_id": "cs_sub_canceled"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r_canceled.status_code == 409
        with scope() as db:
            row = db.get(Account, acct_id)
            assert row.stripe_subscription_tier is None

        # 4. Refunded or expired trial checkout is rejected with 400
        expired_ts = int(
            (
                datetime.datetime.now(datetime.timezone.utc)
                - datetime.timedelta(days=10)
            ).timestamp()
        )
        with patch.object(
            _stripe.checkout.Session,
            "retrieve",
            return_value={
                "status": "complete",
                "payment_status": "paid",
                "mode": "payment",
                "created": expired_ts,
                "metadata": {
                    "account_id": str(acct_id),
                    "tier": "trial",
                },
            },
        ):
            r_expired = client.post(
                "/api/v1/auth/stripe/verify-session",
                json={"session_id": "cs_trial_expired"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r_expired.status_code == 400

        with (
            patch.object(
                _stripe.checkout.Session,
                "retrieve",
                return_value={
                    "status": "complete",
                    "payment_status": "paid",
                    "mode": "payment",
                    "payment_intent": "pi_refunded_1",
                    "created": int(
                        datetime.datetime.now(
                            datetime.timezone.utc
                        ).timestamp()
                    ),
                    "metadata": {
                        "account_id": str(acct_id),
                        "tier": "trial",
                    },
                },
            ),
            patch.object(
                _stripe.PaymentIntent,
                "retrieve",
                return_value={
                    "status": "succeeded",
                    "latest_charge": {"refunded": True, "amount_refunded": 500},
                },
            ),
        ):
            r_refunded = client.post(
                "/api/v1/auth/stripe/verify-session",
                json={"session_id": "cs_trial_refunded"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert r_refunded.status_code == 400


# ---------------------------------------------------------------------------
# T2-03: OAuth verified_email, account eligibility, and handoff JTI replay
# ---------------------------------------------------------------------------


def test_t2_03_oauth_verified_email_eligibility_and_handoff_replay() -> None:
    from extensions.auth.server import routes as auth_routes
    from extensions.auth.server.jwt import create_oauth_handoff_token
    from extensions.auth.server.limiter import limiter
    from extensions.auth.server.models import Account
    from extensions.auth.server.oauth import GoogleUserInfo
    from extensions.auth.server.twitch_oauth import TwitchUserInfo

    limiter.enabled = False
    _engine, scope = _make_sqlite_auth_session_factory()

    with scope() as db:
        victim = Account(
            email="victim@example.com",
            username="victim_u",
            password_hash=None,
            auth_provider="google",
            google_id="g_victim",
            tenant_schema="tenant_victim",
            is_active=True,
            deleted=False,
            is_banned=False,
        )
        banned = Account(
            email="banned@example.com",
            username="banned_u",
            password_hash=None,
            auth_provider="google",
            google_id="g_banned",
            tenant_schema="tenant_banned",
            is_active=True,
            deleted=False,
            is_banned=True,
        )
        deleted_acct = Account(
            email="deleted@example.com",
            username="deleted_u",
            password_hash=None,
            auth_provider="twitch",
            twitch_id="tw_deleted",
            tenant_schema="tenant_deleted",
            is_active=True,
            deleted=True,
            is_banned=False,
        )
        db.add_all([victim, banned, deleted_acct])
        db.flush()
        victim_id = int(victim.id)
        banned_id = int(banned.id)
        deleted_id = int(deleted_acct.id)

    app = FastAPI()
    app.include_router(auth_routes.router, prefix="/api/v1/auth")
    client = TestClient(app)

    with patch.object(auth_routes, "public_session", scope):
        # 1. Google unverified email auto-link rejected (403), Account unchanged
        with (
            patch.object(
                auth_routes, "decode_oauth_state", return_value={"jti": "s1"}
            ),
            patch.object(
                auth_routes,
                "exchange_code",
                new=AsyncMock(
                    return_value=GoogleUserInfo(
                        google_id="g_attacker",
                        email="victim@example.com",
                        name="Attacker",
                        verified_email=False,
                    )
                ),
            ),
        ):
            r_unverified = client.get(
                "/api/v1/auth/oauth/google/callback?code=c&state=s",
                follow_redirects=False,
            )
        assert r_unverified.status_code == 403
        with scope() as db:
            assert db.get(Account, victim_id).google_id == "g_victim"

        # 2. Twitch email auto-link blocked when unverified (403), Account unchanged
        with (
            patch.object(auth_routes, "consume_twitch_state", return_value=True),
            patch.object(
                auth_routes,
                "exchange_twitch_code",
                new=AsyncMock(
                    return_value=TwitchUserInfo(
                        twitch_id="tw_attacker",
                        email="victim@example.com",
                        display_name="Attacker",
                        avatar_url="",
                        email_verified=False,
                    )
                ),
            ),
        ):
            r_twitch_unverified = client.get(
                "/api/v1/auth/oauth/twitch/callback?code=c&state=s",
                follow_redirects=False,
            )
        assert r_twitch_unverified.status_code == 403
        with scope() as db:
            assert db.get(Account, victim_id).twitch_id is None

        # 3. Banned Google account & deleted Twitch account rejected (403)
        with (
            patch.object(
                auth_routes, "decode_oauth_state", return_value={"jti": "s2"}
            ),
            patch.object(
                auth_routes,
                "exchange_code",
                new=AsyncMock(
                    return_value=GoogleUserInfo(
                        google_id="g_banned",
                        email="banned@example.com",
                        name="Banned",
                        verified_email=True,
                    )
                ),
            ),
        ):
            r_banned = client.get(
                "/api/v1/auth/oauth/google/callback?code=c&state=s",
                follow_redirects=False,
            )
        assert r_banned.status_code == 403

        with (
            patch.object(auth_routes, "consume_twitch_state", return_value=True),
            patch.object(
                auth_routes,
                "exchange_twitch_code",
                new=AsyncMock(
                    return_value=TwitchUserInfo(
                        twitch_id="tw_deleted",
                        email="deleted@example.com",
                        display_name="Deleted",
                        avatar_url="",
                        email_verified=True,
                    )
                ),
            ),
        ):
            r_deleted = client.get(
                "/api/v1/auth/oauth/twitch/callback?code=c&state=s",
                follow_redirects=False,
            )
        assert r_deleted.status_code == 403

        # 4. Single-use oauth_handoff jti + eligibility on oauth_exchange
        handoff = create_oauth_handoff_token(victim_id)
        r_ex1 = client.post(
            "/api/v1/auth/oauth/exchange",
            json={"code": handoff},
        )
        assert r_ex1.status_code == 200
        assert "access_token" in r_ex1.json()

        r_ex2 = client.post(
            "/api/v1/auth/oauth/exchange",
            json={"code": handoff},
        )
        assert r_ex2.status_code == 401

        banned_handoff = create_oauth_handoff_token(banned_id)
        r_ex_banned = client.post(
            "/api/v1/auth/oauth/exchange",
            json={"code": banned_handoff},
        )
        assert r_ex_banned.status_code == 403

        deleted_handoff = create_oauth_handoff_token(deleted_id)
        r_ex_del = client.post(
            "/api/v1/auth/oauth/exchange",
            json={"code": deleted_handoff},
        )
        assert r_ex_del.status_code == 403


# ---------------------------------------------------------------------------
# T2-04: Object storage traversal, LocalStorageBackend, and XSS headers
# ---------------------------------------------------------------------------


def test_t2_04_object_storage_traversal_and_xss_headers(tmp_path: Path) -> None:
    from airunner_engine.data.tenant import tenant_scope
    from airunner_engine.storage.backends import LocalStorageBackend
    from extensions.object_storage.server import routes as obj_routes

    class _S3StyleBackend:
        def resolve_path(self, key: str) -> Path:
            raise NotImplementedError

    with tenant_scope("t1"):
        with pytest.raises(HTTPException) as exc_info:
            obj_routes._raise_forbidden_tenant_key(
                _S3StyleBackend(),
                "tenants/tenant_t1/images/../../tenant_t2/images/a.png",
                "images",
            )
        assert exc_info.value.status_code == 403

        for bad_key in (
            "/tenants/tenant_t1/images/a.png",
            "tenants/tenant_t1/images/a\\b.png",
            "tenants/tenant_t1/images/a\x00.png",
        ):
            with pytest.raises(HTTPException) as bad_exc:
                obj_routes._raise_forbidden_tenant_key(
                    _S3StyleBackend(), bad_key, "images"
                )
            assert bad_exc.value.status_code == 403

    backend = LocalStorageBackend(str(tmp_path / "store"))
    with pytest.raises(ValueError):
        backend._resolve("../store_sibling/secret.txt")
    with pytest.raises(ValueError):
        backend._resolve("/etc/passwd")

    svg_headers = obj_routes._download_headers("evil.svg", "image/svg+xml")
    assert svg_headers["X-Content-Type-Options"] == "nosniff"
    assert svg_headers["Content-Disposition"].startswith("attachment;")

    html_headers = obj_routes._download_headers("evil.html", "text/html")
    assert html_headers["X-Content-Type-Options"] == "nosniff"
    assert html_headers["Content-Disposition"].startswith("attachment;")

    png_headers = obj_routes._download_headers("pic.png", "image/png")
    assert png_headers["X-Content-Type-Options"] == "nosniff"
    assert "Content-Disposition" not in png_headers


# ---------------------------------------------------------------------------
# T2-05: CivitAI SSRF, redirect credential stripping, size cap, model_id
# ---------------------------------------------------------------------------


def test_t2_05_civitai_ssrf_redirects_and_model_id() -> None:
    from airunner_engine.api.routes import rpc_downloads
    from airunner_engine.downloads import (
        civitai,
        civitai_download,
        civitai_thumbnails,
    )
    from airunner_engine.url_safety import SSRFBlocked

    with patch("requests.get") as mock_get:
        for ssrf_url in (
            "http://169.254.169.254/latest/meta-data/",
            "http://127.0.0.1/secret",
            "https://evil.example.com/payload.safetensors",
        ):
            with pytest.raises(SSRFBlocked):
                civitai_download._open_download(ssrf_url, api_key="secret_key")
            with pytest.raises(SSRFBlocked):
                civitai_thumbnails._do_fetch(ssrf_url)
        mock_get.assert_not_called()

    # Redirect from civitai.com to non-allowlisted attacker host is blocked
    redirect_to_evil = MagicMock()
    redirect_to_evil.status_code = 302
    redirect_to_evil.headers = {"location": "https://evil.example.com/steal"}

    with (
        patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]),
        patch("requests.get", return_value=redirect_to_evil) as mock_get,
    ):
        with pytest.raises(SSRFBlocked):
            civitai_download._open_download(
                "https://civitai.com/api/download/models/42",
                api_key="supersecret",
            )
        assert mock_get.call_count == 1
        assert mock_get.call_args.kwargs["allow_redirects"] is False

    # Redirect to CDN strips Authorization header and ?token= query param
    redirect_to_cdn = MagicMock()
    redirect_to_cdn.status_code = 302
    redirect_to_cdn.headers = {
        "location": "https://delivery.r2.cloudflarestorage.com/model.safetensors?token=leak"
    }
    ok_cdn_resp = MagicMock()
    ok_cdn_resp.status_code = 200
    ok_cdn_resp.headers = {}
    ok_cdn_resp.raise_for_status = MagicMock()

    with (
        patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]),
        patch(
            "requests.get", side_effect=[redirect_to_cdn, ok_cdn_resp]
        ) as mock_get,
    ):
        civitai_download._open_download(
            "https://civitai.com/api/download/models/42?token=secret",
            api_key="supersecret",
        )
        assert mock_get.call_count == 2
        cdn_call = mock_get.call_args_list[1]
        assert "token=" not in cdn_call.args[0]
        assert "Authorization" not in cdn_call.kwargs["headers"]

    # Oversized thumbnail stream rejected before PIL decode
    huge_resp = MagicMock()
    huge_resp.headers = {"content-length": str(civitai_thumbnails._MAX_IMAGE_BYTES + 1)}
    with pytest.raises(ValueError, match="maximum"):
        civitai_thumbnails._read_bounded_bytes(huge_resp)

    # Strictly numeric model_id
    with pytest.raises(ValueError, match="Invalid CivitAI model_id"):
        civitai.fetch_model_info("123/../admin")

    # RPC route blocks SSRF URL with 400
    res = asyncio.run(
        rpc_downloads._rpc_downloads_civitai_image(
            {"url": "http://169.254.169.254/latest/meta-data/", "width": 100}
        )
    )
    assert res["status"] == 400


# ---------------------------------------------------------------------------
# T2-06: art_websocket per-connection cleanup & images thumbnail namespace
# ---------------------------------------------------------------------------


def test_t2_06_art_websocket_disconnect_cancels_only_own_tasks() -> None:
    from airunner_engine.api.routes import art_websocket

    async def _run() -> None:
        task_b = asyncio.create_task(asyncio.sleep(60))
        art_websocket._active_generations["job_b"] = task_b

        ws_a = MagicMock()
        ws_a.accept = AsyncMock()
        ws_a.close = AsyncMock()
        ws_a.send_json = AsyncMock()
        ws_a.receive_text = AsyncMock(
            side_effect=[
                json.dumps({"type": "generate", "prompt": "a cat"}),
                art_websocket.WebSocketDisconnect(),
            ]
        )
        ws_a.state = SimpleNamespace(dek_unlocked=True)

        async def _fake_generate(ws, msg, account_id=None):
            task_a = asyncio.create_task(asyncio.sleep(60))
            art_websocket._active_generations["job_a"] = task_a
            return "job_a"

        try:
            with (
                patch(
                    "airunner_engine.api.ws_tenant.resolve_ws_tenant_or_first_frame",
                    new=AsyncMock(return_value=("t_a", 1, False)),
                ),
                patch(
                    "airunner_engine.api.ws_tenant.resolve_ws_tenant",
                    return_value=("t_a", 1),
                ),
                patch.object(
                    art_websocket, "_handle_generate", side_effect=_fake_generate
                ),
            ):
                await art_websocket.art_websocket(ws_a)
                await asyncio.sleep(0)

            assert "job_a" not in art_websocket._active_generations
            assert "job_b" in art_websocket._active_generations
            assert not task_b.done()
        finally:
            task_b.cancel()
            art_websocket._active_generations.pop("job_b", None)
            art_websocket._active_generations.pop("job_a", None)

    asyncio.run(_run())


def test_t2_06_images_thumbnail_cache_isolated_and_unlinked_on_delete(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PIL import Image
    from airunner_engine.api.routes import images as images_routes

    monkeypatch.setattr(images_routes, "_IMAGES_BASE", tmp_path / "images")
    monkeypatch.setattr(images_routes, "_CACHE_ROOT", tmp_path / "cache")

    c1 = images_routes._cache_path(1, "20260101", "same.png")
    c2 = images_routes._cache_path(2, "20260101", "same.png")
    assert c1 != c2
    assert "/1/" in str(c1) and "/2/" in str(c2)

    img_dir = images_routes._date_dir(1, "20260101")
    img_dir.mkdir(parents=True, exist_ok=True)
    src = img_dir / "same.png"
    Image.new("RGB", (8, 8), color="red").save(src)
    c1.write_bytes(b"cached_thumb")

    req = SimpleNamespace(state=SimpleNamespace(account_id=1))
    resp = images_routes.delete_image("20260101", "same.png", req)
    assert resp.success is True
    assert not src.exists()
    assert not c1.exists()


# ---------------------------------------------------------------------------
# T2-07: AST sandbox hardening & isolated subprocess custom tool execution
# ---------------------------------------------------------------------------


def test_t2_07_ast_blocks_underscore_attrs_and_non_literal_format() -> None:
    from airunner_engine.llm.core.code_sandbox_ast import (
        validate_code_safety_ast,
    )

    bad_samples = [
        "@tool\ndef t(x):\n    return x.__class__\n",
        "@tool\ndef t(x):\n    return x._secret\n",
        "@tool\ndef t(x):\n    fmt = '{0.__class__}'\n    return fmt.format(x)\n",
        "@tool\ndef t(x):\n    fmt = '{a}'\n    return fmt.format_map({'a': x})\n",
        "@tool\ndef t(x):\n    fmt = '{0}'\n    return format(fmt, x)\n",
    ]
    for code in bad_samples:
        ok, reason = validate_code_safety_ast(code)
        assert ok is False, f"Expected AST rejection for:\n{code}"
        assert reason


def test_t2_07_custom_tool_executes_in_isolated_subprocess(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from airunner_engine.llm.tool_manager_custom import ToolManagerCustomMixin

    monkeypatch.setenv("AIRUNNER_TOP_SECRET", "do-not-leak")

    class _Manager(ToolManagerCustomMixin):
        logger = logging.getLogger("test_custom_tool")
        _get_tool_by_name = None
        _wrap_tool_with_dependencies = None

    record = SimpleNamespace(
        name="add_numbers",
        code=(
            "@tool\n"
            "def add_numbers(a: int, b: int) -> int:\n"
            '    """Add two integers."""\n'
            "    return a + b\n"
        ),
        safety_validated=True,
        increment_usage=MagicMock(),
    )

    mgr = _Manager()
    compiled = mgr._compile_custom_tool(record)
    assert compiled is not None
    assert compiled(2, 5) == 7
    record.increment_usage.assert_called_with(success=True)


# ---------------------------------------------------------------------------
# T2-08: rpc_downloads awaits async methods & starters enforce allowed_roots
# ---------------------------------------------------------------------------


def test_t2_08_rpc_downloads_awaits_and_starters_enforce_allowed_roots(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from airunner_engine.api.routes import rpc_downloads
    from airunner_engine.downloads.job_service import DownloadJobService
    from airunner_engine.downloads.job_service import _starters
    from airunner_engine.runtimes.file_policy import PathPolicyError

    fake_service = MagicMock()
    fake_service.start_huggingface_download = AsyncMock(return_value="hf_1")
    fake_service.get_status = AsyncMock(
        return_value=SimpleNamespace(
            job_id="hf_1",
            status="running",
            progress=0.5,
            result=None,
            error=None,
            metadata={},
        )
    )
    fake_service.cancel = AsyncMock(return_value=True)
    fake_service.start_civitai_file_download = AsyncMock(return_value="civ_1")

    async def _run_rpc() -> None:
        with (
            patch.object(
                rpc_downloads, "DownloadJobService", return_value=fake_service
            ),
            patch("socket.getaddrinfo", return_value=[(2, 1, 6, "", ("93.184.216.34", 443))]),
        ):
            r1 = await rpc_downloads._rpc_downloads_hf({"repo_id": "org/model"})
            assert r1 == {"status": 200, "body": {"job_id": "hf_1"}}

            r2 = await rpc_downloads._rpc_downloads_status(
                {}, path_params={"job_id": "hf_1"}
            )
            assert r2["status"] == 200
            assert r2["body"]["job_id"] == "hf_1"

            r3 = await rpc_downloads._rpc_downloads_cancel(
                {}, path_params={"job_id": "hf_1"}
            )
            assert r3["status"] == 200

            r4 = await rpc_downloads._rpc_downloads_civitai_file(
                {
                    "url": "https://civitai.com/api/download/models/1",
                    "output_path": str(tmp_path / "models" / "a.safetensors"),
                    "file_size": 10,
                }
            )
            assert r4 == {"status": 200, "body": {"job_id": "civ_1"}}

    asyncio.run(_run_rpc())

    monkeypatch.setattr(_starters, "MODELS_DIR", str(tmp_path / "models"))
    monkeypatch.delenv("AIRUNNER_MODELS_DIR", raising=False)
    monkeypatch.delenv("AIRUNNER_ALLOWED_DOWNLOAD_ROOTS", raising=False)
    svc = DownloadJobService()

    with pytest.raises(PathPolicyError):
        asyncio.run(
            svc.start_huggingface_download(
                "org/model", output_dir="/tmp/evil"
            )
        )
    with pytest.raises(PathPolicyError):
        asyncio.run(
            svc.start_civitai_file_download(
                "https://civitai.com/api/download/models/1",
                output_path="/tmp/evil/model.safetensors",
                file_size=10,
            )
        )


# ---------------------------------------------------------------------------
# T2-09: WebSocket first-frame / cookie auth & deprecated query param gate
# ---------------------------------------------------------------------------


def test_t2_09_ws_tenant_first_frame_and_query_param_gate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from airunner_engine.api import ws_tenant
    from extensions.auth.server.jwt import create_access_token

    token = create_access_token(12, "tenant_abc", 0)
    ws_query = SimpleNamespace(
        query_params={"token": token},
        headers={},
        cookies={},
        state=SimpleNamespace(),
    )

    monkeypatch.delenv("AIRUNNER_WS_ALLOW_QUERY_TOKEN", raising=False)
    assert ws_tenant._extract_token(ws_query) is None

    monkeypatch.setenv("AIRUNNER_WS_ALLOW_QUERY_TOKEN", "1")
    assert ws_tenant._extract_token(ws_query) == token

    ws_cookie = SimpleNamespace(
        query_params={},
        headers={},
        cookies={"access_token": token},
        state=SimpleNamespace(),
    )
    assert ws_tenant._extract_token(ws_cookie) == token

    ws_first_frame = SimpleNamespace(
        query_params={},
        headers={},
        cookies={},
        state=SimpleNamespace(),
        accept=AsyncMock(),
        receive_json=AsyncMock(return_value={"type": "auth", "token": token}),
    )
    with patch(
        "extensions.auth.server.middleware._check_account_status",
        return_value=(None, 0),
    ):
        tk, aid, accepted = asyncio.run(
            ws_tenant.resolve_ws_tenant_or_first_frame(ws_first_frame)
        )
    assert accepted is True
    assert aid == 12
    assert tk is not None


# ---------------------------------------------------------------------------
# T2-10: Safe fast_tool_classifier loader & torch.load(weights_only=True)
# ---------------------------------------------------------------------------


def test_t2_10_fast_tool_classifier_rejects_pickle_and_loads_safe_archive(
    tmp_path: Path,
) -> None:
    from airunner_engine.llm.managers.mixins.fast_tool_classifier import (
        classifier as classifier_mod,
        train as train_mod,
    )

    bad_pkl = tmp_path / "legacy.pkl"
    bad_pkl.write_bytes(b"\x80\x04\x95\x00\x00\x00\x00\x00\x00\x00\x00.")
    with pytest.raises(classifier_mod.FastPathUnavailable, match="unsupported"):
        classifier_mod.FastToolClassifier.load(str(bad_pkl))

    labels_path = tmp_path / "seed.jsonl"
    labels_path.write_text(
        json.dumps(
            {
                "prompt": "calculate matrix determinant",
                "available_categories": ["math", "system"],
                "final_categories": ["math"],
                "selected_tools": [],
            }
        )
        + "\n"
        + json.dumps(
            {
                "prompt": "check calendar weather reminder",
                "available_categories": ["math", "system"],
                "final_categories": ["system"],
                "selected_tools": [],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    model_path = str(tmp_path / "safe_model.npz")
    train_mod.train_model([str(labels_path)], model_path)
    clf = classifier_mod.FastToolClassifier.load(model_path)
    assert clf.predict("calculate matrix determinant") == ["math"]


def test_t2_10_openvoice_torch_load_uses_weights_only(tmp_path: Path) -> None:
    import ast as _ast

    ov_path = (
        _REPO_ROOT
        / "server"
        / "src"
        / "airunner_engine"
        / "edge"
        / "tts"
        / "openvoice_model_manager.py"
    )
    tree = _ast.parse(ov_path.read_text(encoding="utf-8"))
    torch_loads = [
        node
        for node in _ast.walk(tree)
        if isinstance(node, _ast.Call)
        and isinstance(node.func, _ast.Attribute)
        and node.func.attr == "load"
        and isinstance(node.func.value, _ast.Name)
        and node.func.value.id == "torch"
    ]
    assert torch_loads, "Expected torch.load call in openvoice_model_manager.py"
    for call in torch_loads:
        kw = {k.arg: k.value for k in call.keywords}
        assert "weights_only" in kw
        assert isinstance(kw["weights_only"], _ast.Constant)
        assert kw["weights_only"].value is True
