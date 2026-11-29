"""Shared sanitization for exception text sent to clients.

Exceptions (especially SQLAlchemy/psycopg errors) can embed SQL text,
bound parameters, file paths, or other internals. Nothing derived from
``str(exc)`` may reach a client directly — log the full exception
server-side and return a generic message instead, gated by
``AIRUNNER_DEBUG`` for local troubleshooting only.
"""

from __future__ import annotations

import logging
import os
import re

_NO_ENDPOINTS_RE = re.compile(
    r"No endpoints found for ([A-Za-z0-9][A-Za-z0-9._:/-]{0,80})"
)


def sanitize_exception_message(exc: Exception) -> str:
    """Return a client-safe message for *exc*."""
    debug = os.environ.get("AIRUNNER_DEBUG", "0") == "1"
    if debug:
        return str(exc)
    unavailable = _provider_unavailable_message(exc)
    if unavailable is not None:
        return unavailable
    gated = _account_gate_message(exc)
    if gated is not None:
        return gated
    if _is_dek_missing_error(exc):
        return (
            "Your encryption session has expired. "
            "Please log out and back in to continue."
        )
    return "Internal server error"


def sanitize_exception_code(exc: Exception) -> str | None:
    """Return a stable machine-readable error code for *exc*, or None.

    The client uses this to react programmatically (e.g. force logout)
    rather than pattern-matching human-readable prose.
    """
    if _is_dek_missing_error(exc):
        return "encryption_session_expired"
    return None


def _provider_unavailable_message(exc: Exception) -> str | None:
    """Return a safe message when no provider serves the model.

    Matches only the routing-failure prefix and a strict model-id
    shape; anything else falls back to the generic message so raw
    provider payloads never reach clients.
    """
    try:
        text = str(exc)
    except Exception:
        return None
    match = _NO_ENDPOINTS_RE.search(text)
    if not match:
        return None
    model = match.group(1).rstrip(".")
    return f"Model {model} has no available provider right now."


_ACCOUNT_GATE_MARKER = "requires you to complete the following before use"


def _account_gate_message(exc: Exception) -> str | None:
    """Return a safe message when the provider gates the model."""
    try:
        text = str(exc)
    except Exception:
        return None
    if _ACCOUNT_GATE_MARKER not in text:
        return None
    return (
        "The chat model needs an account confirmation (such as "
        "18+ age verification) on the OpenRouter dashboard."
    )


def _is_dek_missing_error(exc: Exception) -> bool:
    """Return True when *exc* is the DEK-not-cached RuntimeError.

    Raised by ``UserEncryptedText.process_bind_param`` when no
    per-request DEK is available.  The message is a developer-authored
    string with no SQL, bound parameters, or internal paths — we check
    the message prefix rather than importing from the crypto module to
    avoid a circular dependency.
    """
    return bool(
        isinstance(exc, RuntimeError)
        and exc.args
        and isinstance(exc.args[0], str)
        and exc.args[0].startswith("UserEncryptedText:")
    )


def log_and_sanitize(
    exc: Exception,
    *,
    logger: logging.Logger,
    context: str,
) -> str:
    """Log the full exception, return the sanitized client message."""
    logger.error("%s: %s", context, exc, exc_info=True)
    return sanitize_exception_message(exc)
