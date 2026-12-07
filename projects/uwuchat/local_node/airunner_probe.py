"""Probe a local Capsize-Games/airunner engine and discover its token.

Loopback/LAN only: callers validate addresses through the offline gate
before probing. Loopback token auto-discovery reads the owner-only
``loopback_token`` file produced by ``Capsize-Games/airunner`` without
following symlinks. HTTP redirects are refused and responses are bounded.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

from projects.uwuchat.local_node.model_probe import (
    CODE_BAD_REPLY,
    CODE_NO_REPLY,
    PROBE_TIMEOUT_SECONDS,
    ProbeError,
)

CODE_AUTH_REQUIRED = "auth_required"
DEFAULT_AIRUNNER_BASE_URL = "http://127.0.0.1:8080/v1"
DEFAULT_AIRUNNER_MODEL = "airunner"
_MAX_PROBE_BYTES = 65_536


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Refuse HTTP redirects so tokens never cross origins on probe."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """Reject any HTTP redirect response."""
        return None


def airunner_v1_base(base_url: str) -> str:
    """Normalize *base_url* to the engine's OpenAI-compatible ``/v1`` base."""
    root = (base_url or DEFAULT_AIRUNNER_BASE_URL).strip().rstrip("/")
    if root.endswith("/v1"):
        return root
    return f"{root}/v1"


def discover_loopback_token() -> str:
    """Return the local AI Runner loopback token if present and safe."""
    base = (os.environ.get("AIRUNNER_BASE_PATH") or "").strip()
    candidates: list[Path] = []
    if base:
        candidates.append(Path(base) / "config" / "loopback_token")
    xdg = (os.environ.get("XDG_DATA_HOME") or "").strip()
    if xdg:
        candidates.append(Path(xdg) / "airunner" / "config" / "loopback_token")
    candidates.append(
        Path.home() / ".local" / "share" / "airunner" / "config"
        / "loopback_token"
    )
    for path in candidates:
        try:
            if path.is_symlink() or not path.is_file():
                continue
            token = path.read_text(encoding="utf-8").strip()
            if token:
                return token
        except OSError:
            continue
    return ""


def _build_headers(api_key: str) -> dict[str, str]:
    """Build request headers for probing the local AI Runner engine."""
    headers = {"Accept": "application/json"}
    token = api_key.strip() or discover_loopback_token()
    if token:
        headers["X-AIRunner-Token"] = token
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _extract_model_ids(payload: object) -> list[str]:
    """Extract model IDs from an OpenAI-compatible ``/v1/models`` reply."""
    if not isinstance(payload, dict):
        raise ProbeError(CODE_BAD_REPLY)
    data = payload.get("data")
    if not isinstance(data, list):
        raise ProbeError(CODE_BAD_REPLY)
    return [
        str(entry["id"])
        for entry in data
        if isinstance(entry, dict) and entry.get("id")
    ]


def _read_probe_json(url: str, headers: dict[str, str]) -> object:
    """Fetch bounded JSON without proxy or HTTP redirect following."""
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), _NoRedirect()
    )
    req = urllib.request.Request(url, headers=headers)
    with opener.open(req, timeout=PROBE_TIMEOUT_SECONDS) as reply:
        raw = reply.read(_MAX_PROBE_BYTES + 1)
    if len(raw) > _MAX_PROBE_BYTES:
        raise ProbeError(CODE_BAD_REPLY)
    return json.loads(raw.decode("utf-8"))


def list_airunner_models(base_url: str, api_key: str = "") -> list[str]:
    """Return model IDs served by a local AI Runner engine at *base_url*."""
    url = f"{airunner_v1_base(base_url)}/models"
    try:
        payload = _read_probe_json(url, _build_headers(api_key))
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise ProbeError(CODE_AUTH_REQUIRED) from None
        raise ProbeError(CODE_BAD_REPLY) from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise ProbeError(CODE_NO_REPLY) from None
    except ValueError:
        raise ProbeError(CODE_BAD_REPLY) from None
    return _extract_model_ids(payload)


def verify_airunner_endpoint(
    base_url: str, model: str, api_key: str = ""
) -> str:
    """Verify the AI Runner engine responds and return a resolved model ID."""
    models = list_airunner_models(base_url, api_key=api_key)
    if model:
        return model
    return models[0] if models else DEFAULT_AIRUNNER_MODEL


__all__ = [
    "CODE_AUTH_REQUIRED",
    "DEFAULT_AIRUNNER_BASE_URL",
    "DEFAULT_AIRUNNER_MODEL",
    "airunner_v1_base",
    "discover_loopback_token",
    "list_airunner_models",
    "verify_airunner_endpoint",
]
