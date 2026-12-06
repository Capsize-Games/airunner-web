"""Auth extension — JWT authentication middleware.

Extracts and validates the Bearer token from the ``Authorization``
header on every request (except public paths like /health and /auth/*).
On success, sets ``request.state.account_id`` and configures the tenant
context via ``set_tenant()``.

On failure, returns 401 with no further processing.
"""

from __future__ import annotations

import os

from airunner_engine.api.server_middleware import (
    LOCKED_SESSION_PATHS,
)
from airunner_engine.utils.crypto.dek_cache import (
    cache_get,
    cache_touch,
    reset_user_dek,
    set_user_dek,
)
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from extensions.auth.server.jwt import decode_token
from extensions.auth.server.limiter import limiter
from extensions.auth.server.storage import (
    key_for_schema as tenant_key_from_schema,
)
from extensions.auth.server.storage import (
    reset_tenant,
    set_tenant,
)


def _is_static_ui_request(path: str, method: str) -> bool:
    """Return whether one request targets the built client UI.

    Only in deployments where this process serves the SPA
    itself (``AIRUNNER_STATIC_DIR`` set to a real build — the
    one-origin Local Node). The browser cannot attach a Bearer
    token to the initial page or asset loads, so those GETs
    must reach the static mount; every ``/api/`` path still
    requires auth exactly as before. Hosted deployments never
    set the env (Caddy serves the UI), so their behavior is
    unchanged.
    """
    if method not in {"GET", "HEAD"} or path.startswith("/api/"):
        return False
    static_dir = os.environ.get("AIRUNNER_STATIC_DIR", "").strip()
    return bool(static_dir) and os.path.isdir(static_dir)


def _account_validation_handler(
    request: Request, exc: Exception,
) -> JSONResponse:
    """Map AccountValidationError to HTTP 400."""
    return JSONResponse(
        status_code=400,
        content={"detail": str(exc)},
    )


def _locked_session_allowed(path: str) -> bool:
    """Keep account recovery and the explicit unlock flow available."""
    return path in LOCKED_SESSION_PATHS


def register(app: FastAPI) -> None:
    """Register the JWT authentication middleware on *app*.

    Called automatically by the extension loader when the module
    exists at ``extensions/auth/server/middleware.py``.
    """
    from airunner_engine.api.server_middleware import PUBLIC_PATHS

    from extensions.auth.server.routes import AccountValidationError

    app.state.limiter = limiter
    app.add_exception_handler(
        RateLimitExceeded, _rate_limit_exceeded_handler,
    )
    app.add_exception_handler(
        AccountValidationError, _account_validation_handler,
    )
    app.add_middleware(SlowAPIMiddleware)

    @app.middleware("http")
    async def auth_middleware(request: Request, call_next):
        # Public paths — skip auth.  Single source of truth imported from
        # the framework (airunner_engine.api.server_middleware.PUBLIC_PATHS)
        # so this set can never drift from the framework middleware's set.
        path = request.url.path
        if (
            path in PUBLIC_PATHS
            or request.method == "OPTIONS"
            or _is_static_ui_request(path, request.method)
        ):
            return await call_next(request)

        # Extract Bearer token.
        #
        # Plain HTTP requests must use the Authorization header:
        # accepting tokens in the query string would leak them into
        # proxy/CDN access logs, browser history and Referer headers.
        #
        # The ?token= branch below is unreachable as registered. This is
        # an @app.middleware("http") handler, and Starlette runs HTTP
        # middleware only for HTTP scopes, so a WebSocket upgrade never
        # passes through here and scope["type"] is never "websocket".
        # WebSocket authentication is handled on its own path rather
        # than by this middleware. The branch is kept because it states
        # the intended rule for the upgrade handshake, where a browser
        # cannot set the header — but nothing today relies on it, and
        # anything that needs it must first make WebSocket scopes reach
        # this middleware.
        auth_header = request.headers.get("Authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
        elif (
            request.scope.get("type") == "websocket"
            and request.query_params.get("token")
        ):
            token = request.query_params["token"]
        else:
            return JSONResponse(
                status_code=401,
                content={"error": "Missing or invalid Authorization header"},
            )
        payload = decode_token(token, expected_type="access")

        if payload is None:
            return JSONResponse(
                status_code=401,
                content={"error": "Invalid or expired token"},
            )

        # Set tenant context for the duration of this request.
        #
        # The JWT carries the fully-qualified schema (e.g. ``tenant_ab12_joe``)
        # but ``set_tenant`` expects the *raw* key — the DB session layer
        # re-applies the prefix via ``schema_for_key``.  Passing the
        # schema directly would double-prefix it (``tenant_tenant_ab12_joe``)
        # and point every query at a non-existent schema.
        tenant_schema = payload.get("tenant", "")
        tenant_key = tenant_key_from_schema(tenant_schema)
        if not tenant_key:
            return JSONResponse(
                status_code=401,
                content={"error": "Token missing tenant context"},
            )

        token = set_tenant(tenant_key)
        account_id = int(payload["sub"])
        request.state.account_id = account_id
        dek_unlocked = bool(payload.get("dek_unlocked", True))
        request.state.dek_unlocked = dek_unlocked

        # Set the per-request DEK contextvar if a DEK is cached for
        # this account.  This allows UserEncryptedText columns to
        # encrypt/decrypt without re-deriving the KEK on every query.
        # Sliding-expiry touch keeps the cache alive for active users.
        dek = cache_get(account_id) if dek_unlocked else None
        dek_token = set_user_dek(dek) if dek is not None else None
        if dek is not None:
            cache_touch(account_id)

        # Enforce deleted / suspended status.  A single-row-by-PK query on
        # the accounts table is negligible overhead and means the server
        # reacts instantly when an admin suspends or deletes an account —
        # no token-version bump required.
        #
        # Deleted accounts get 401 (same as an invalid token).
        # Suspended accounts may only hit the handful of auth endpoints
        # needed to read their status, refresh tokens, or sign out.
        try:
            _status, _db_ver = _check_account_status(
                int(payload["sub"]),
            )
        except RuntimeError:
            if dek_token is not None:
                reset_user_dek(dek_token)
            reset_tenant(token)
            return JSONResponse(
                status_code=503,
                content={
                    "error": "Service temporarily unavailable — "
                    "please try again shortly."
                },
            )
        if _status == "deleted":
            if dek_token is not None:
                reset_user_dek(dek_token)
            reset_tenant(token)
            return JSONResponse(
                status_code=401,
                content={"error": "Account not found"},
            )
        if _status == "banned":
            if dek_token is not None:
                reset_user_dek(dek_token)
            reset_tenant(token)
            return JSONResponse(
                status_code=403,
                content={"error": "Account banned"},
            )
        if _status == "suspended" and not _is_suspended_safe_path(
            request.url.path
        ):
            if dek_token is not None:
                reset_user_dek(dek_token)
            reset_tenant(token)
            return JSONResponse(
                status_code=403,
                content={
                    "error": "Your account has been suspended. "
                    "Please contact support."
                },
            )

        # Reject access tokens whose ``ver`` claim is older than the
        # account's current ``token_version`` (bumped on logout and
        # password-change).  This closes the window where a stolen
        # access token remains valid until its TTL expires.
        _token_ver = int(payload.get("ver", 0))
        if _token_ver < _db_ver:
            if dek_token is not None:
                reset_user_dek(dek_token)
            reset_tenant(token)
            return JSONResponse(
                status_code=401,
                content={
                    "error": "Token has been revoked "
                    "(logout or password change)"
                },
            )

        if not dek_unlocked and not _locked_session_allowed(path):
            reset_tenant(token)
            return JSONResponse(
                status_code=423,
                content={"error": "encryption_unlock_required"},
            )

        try:
            return await call_next(request)
        finally:
            # Always clear DEK and tenant context so neither leaks to
            # the next request handled on this worker's thread.
            if dek_token is not None:
                reset_user_dek(dek_token)
            reset_tenant(token)

    app.state.project_auth_registered = True


_SUSPENDED_SAFE_PREFIXES = (
    "/api/v1/auth/me",
    "/api/v1/auth/refresh",
    "/api/v1/auth/logout",
    "/api/v1/auth/verify",
)


def _is_suspended_safe_path(path: str) -> bool:
    """Return True for auth endpoints suspended users may access."""
    return any(path.startswith(prefix) for prefix in _SUSPENDED_SAFE_PREFIXES)


def _check_account_status(
    account_id: int,
) -> tuple[str | None, int]:
    """Return ``(status, token_version)`` for an account ID.

    *status* is ``'deleted'``, ``'suspended'``, ``'banned'``, or
    ``None`` (active).  *token_version* is the account's current token
    version (0 when no explicit logout/bump has occurred).

    Raises ``RuntimeError`` when the database is unreachable — the
    caller MUST treat this as a 503 (fail-closed) rather than silently
    allowing a potentially banned or deleted account through.
    """
    from extensions.auth.server.models import Account
    from extensions.auth.server.storage import public_session

    try:
        with public_session() as session:
            account = (
                session.query(Account)
                .filter(Account.id == account_id)
                .first()
            )
            if account is None or account.deleted:
                return "deleted", 0
            status: str | None = None
            if account.is_banned:
                status = "banned"
            elif account.is_suspended:
                status = "suspended"
            return status, int(account.token_version or 0)
    except Exception as exc:
        raise RuntimeError(
            f"Database unreachable during account-status check "
            f"for account {account_id}"
        ) from exc
