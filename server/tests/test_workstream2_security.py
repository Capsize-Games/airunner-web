"""Unit tests for Workstream 2 security hardening.

Covers per-DEK entity blind indexing, JWT secret length & claim safety,
single-use JTI replay detection, OAuth state type isolation, OIDC RSA
minimum key size, WS subprotocol + mid-session expiry, and cache eviction.
"""

from __future__ import annotations

import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException

from airunner_engine.utils.crypto.data_encryption import DataEncryptionError
from airunner_engine.utils.crypto.dek_cache import (
    cache_get,
    cache_set,
    dek_scope,
)
from airunner_engine.utils.crypto.fhe_cache import (
    fhe_cache_get,
    fhe_cache_set,
)
from airunner_engine.utils.crypto.user_envelope import generate_dek


class TestEntityBlindIndex:
    """Entity blind index isolates tenants by DEK and fails closed."""

    def test_distinct_deks_produce_distinct_128bit_hashes(self) -> None:
        from airunner_engine.entity_resolver import _compute_lookup_hash

        dek_a, dek_b = generate_dek(), generate_dek()
        with dek_scope(dek_a):
            h_a = _compute_lookup_hash("Alice Smith")
            h_a2 = _compute_lookup_hash("  alice   smith ")
        with dek_scope(dek_b):
            h_b = _compute_lookup_hash("Alice Smith")

        assert len(h_a) == 32
        assert h_a == h_a2
        assert h_a != h_b

    def test_fails_closed_without_dek_or_explicit_key(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from airunner_engine.entity_resolver import (
            _compute_lookup_hash,
            resolve_entity,
        )

        monkeypatch.delenv("AIRUNNER_ENTITY_LOOKUP_KEY", raising=False)
        monkeypatch.setenv("AIRUNNER_JWT_SECRET", "s" * 48)
        with pytest.raises(DataEncryptionError):
            _compute_lookup_hash("Alice")
        assert resolve_entity("Alice", chatbot_id=1) is None

    def test_explicit_lookup_key_works_without_dek(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from airunner_engine.entity_resolver import _compute_lookup_hash

        monkeypatch.setenv("AIRUNNER_ENTITY_LOOKUP_KEY", "k" * 32)
        digest = _compute_lookup_hash("Bob")
        assert len(digest) == 32


class TestJwtAndJtiHardening:
    """JWT claim integrity, secret length guard, and single-use JTI."""

    def test_oauth_state_extra_cannot_overwrite_reserved_claims(self) -> None:
        from extensions.auth.server.jwt import (
            create_oauth_state_token,
            decode_token,
        )

        token = create_oauth_state_token(
            extra={"type": "access", "sub": "1", "custom": "ok"}
        )
        assert decode_token(token, expected_type="access") is None
        payload = decode_token(token, expected_type="oauth_state")
        assert payload is not None
        assert payload["type"] == "oauth_state"
        assert payload["custom"] == "ok"
        assert payload["jti"]

    def test_short_jwt_secret_rejected_without_opt_in(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import importlib

        import extensions.auth.server.jwt as jwt_mod

        monkeypatch.delenv("AIRUNNER_ALLOW_DEV_JWT_SECRET", raising=False)
        monkeypatch.setenv("AIRUNNER_JWT_SECRET", "too-short-secret")
        with pytest.raises(RuntimeError):
            importlib.reload(jwt_mod)
        # Restore clean module state for subsequent tests.
        monkeypatch.setenv("AIRUNNER_ALLOW_DEV_JWT_SECRET", "1")
        importlib.reload(jwt_mod)

    def test_consume_jti_single_use(self) -> None:
        from extensions.auth.server.token_jti import (
            clear_local_jtis,
            consume_jti,
        )

        clear_local_jtis()
        assert consume_jti("refresh", "jti-1", 60) is True
        assert consume_jti("refresh", "jti-1", 60) is False
        assert consume_jti("oauth_handoff", "jti-1", 60) is True
        assert consume_jti("refresh", "", 60) is False


class TestOAuthStateTypeIsolation:
    """Integration state JWTs reject tokens minted for other flows."""

    def test_cross_type_state_tokens_rejected(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from projects.uwuchat.server.itch import routes as itch_routes
        from projects.uwuchat.server.steam import _proxy as steam_proxy
        from projects.uwuchat.server.twitch import routes as twitch_routes

        secret = "shared-test-secret-at-least-32-bytes-long!"
        monkeypatch.setattr(twitch_routes, "_JWT_SECRET", secret)
        monkeypatch.setattr(steam_proxy, "_JWT_SECRET", secret)
        monkeypatch.setattr(itch_routes, "_JWT_SECRET", secret)

        twitch_tok = twitch_routes._state_jwt(42)
        steam_tok = steam_proxy._steam_state_jwt(42)
        itch_tok = itch_routes._itch_state_jwt(42)
        assert twitch_tok and steam_tok and itch_tok

        assert twitch_routes._decode_state_jwt(twitch_tok)[0] == 42
        assert twitch_routes._decode_state_jwt(steam_tok)[0] is None
        assert steam_proxy._decode_state_jwt(steam_tok)[0] == 42
        assert steam_proxy._decode_state_jwt(twitch_tok)[0] is None
        assert itch_routes._decode_itch_state(itch_tok) == 42
        assert itch_routes._decode_itch_state(twitch_tok) is None


class TestCapsizeRsaMinimum:
    """OIDC verifier rejects weak RSA signing keys (< 2048 bits)."""

    def test_weak_rsa_key_rejected(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from projects.uwuchat_hosted.server.capsize_identity import (
            token_verifier,
        )

        weak_key = rsa.generate_private_key(
            public_exponent=65537, key_size=1024
        )
        issuer = "https://identity.example.invalid"
        monkeypatch.setenv("CAPSIZE_OIDC_ISSUER", issuer)
        monkeypatch.setenv("CAPSIZE_OIDC_JWKS_URL", "https://jwks.invalid")
        monkeypatch.setenv("CAPSIZE_OIDC_AUDIENCE", "capsize-service")
        monkeypatch.setattr(
            token_verifier,
            "_jwk_client",
            lambda _url: SimpleNamespace(
                get_signing_key_from_jwt=lambda _tok: SimpleNamespace(
                    key=weak_key.public_key()
                )
            ),
        )
        now = datetime.datetime.now(datetime.UTC)
        tok = jwt.encode(
            {
                "iss": issuer,
                "sub": "sub-1",
                "aud": "capsize-service",
                "jti": "id-1",
                "client_id": "uwuchat-web",
                "iat": now,
                "exp": now + datetime.timedelta(minutes=2),
                "scope": "uwuchat:chat",
            },
            weak_key,
            algorithm="RS256",
            headers={"typ": "at+jwt", "kid": "weak"},
        )
        with pytest.raises(HTTPException) as exc:
            token_verifier.verify_capsize_access_token(tok, "uwuchat:chat")
        assert exc.value.status_code == 401


class TestWsSubprotocolAndCacheEviction:
    """WS subprotocol token extraction + unified DEK/FHE eviction."""

    def test_ws_subprotocol_token_extracted(self) -> None:
        from airunner_engine.api.ws_tenant import (
            _extract_token,
            ws_selected_subprotocol,
        )

        ws = MagicMock()
        ws.headers.get.side_effect = lambda k, d="": (
            "json, bearer.my-jwt-token"
            if k == "sec-websocket-protocol"
            else d
        )
        ws.query_params.get.return_value = None
        assert _extract_token(ws) == "my-jwt-token"
        assert ws_selected_subprotocol(ws) == "bearer.my-jwt-token"

    def test_evict_account_key_caches_clears_dek_and_fhe(self) -> None:
        from extensions.auth.server.key_lifecycle import (
            evict_account_key_caches,
        )

        dek = generate_dek()
        cache_set(777, dek)
        fhe_cache_set(777, object())
        assert cache_get(777) is not None
        assert fhe_cache_get(777) is not None
        evict_account_key_caches(777)
        assert cache_get(777) is None
        assert fhe_cache_get(777) is None

    def test_verify_ws_session_active_rejects_revoked_version(self) -> None:
        from airunner_engine.api.ws_tenant import verify_ws_session_active

        ws = MagicMock()
        ws.state.ws_last_status_check = 0.0
        with patch(
            "airunner_engine.api.ws_tenant._extract_token",
            return_value="tok",
        ), patch(
            "airunner_engine.api.ws_tenant._decode_ws_token",
            return_value={"sub": "5", "ver": 1, "dek_unlocked": True},
        ), patch(
            "extensions.auth.server.middleware._check_account_status",
            return_value=(None, 2),
        ):
            assert verify_ws_session_active(ws, recheck_seconds=0.0) is False
