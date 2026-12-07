"""Persisted Local Node AI model choice (settings UI state).

The choice lives in ``model-settings.json`` (owner-only, mode 0600)
inside the node data directory so it survives a restart.  API keys are
stored in the OS keyring when available or sealed via HKDF-SHA256 +
AES-256-GCM (``secret_store``) — never written in plaintext JSON.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from projects.uwuchat.local_node.secret_store import (
    load_api_key,
    store_api_key,
)

MODEL_SETTINGS_FILENAME = "model-settings.json"
PROVIDER_AIRUNNER = "airunner"
PROVIDER_OLLAMA = "ollama"
PROVIDER_OPENROUTER = "openrouter"
PROVIDER_NONE = "none"
PROVIDERS = frozenset(
    {
        PROVIDER_AIRUNNER,
        PROVIDER_OLLAMA,
        PROVIDER_OPENROUTER,
        PROVIDER_NONE,
    }
)
DEFAULT_AIRUNNER_BASE_URL = "http://127.0.0.1:8080/v1"
DEFAULT_OLLAMA_BASE_URL = "http://127.0.0.1:11434"


@dataclass(frozen=True)
class ModelSettings:
    """One saved AI model choice for the Local Node."""

    provider: str = PROVIDER_NONE
    model: str = ""
    base_url: str = ""
    api_key: str = ""

    @property
    def configured(self) -> bool:
        """Return whether this choice can answer chat."""
        if self.provider in (PROVIDER_AIRUNNER, PROVIDER_OLLAMA):
            return True
        if self.provider == PROVIDER_OPENROUTER:
            return bool(self.api_key.strip())
        return False


def settings_path(data_dir: Path | str) -> Path:
    """Return the saved-choice file inside *data_dir*."""
    return Path(data_dir) / MODEL_SETTINGS_FILENAME


def _clean(raw: object, data_dir: Path) -> ModelSettings:
    """Return validated settings from decoded JSON data."""
    if not isinstance(raw, dict):
        return ModelSettings()
    provider = str(raw.get("provider") or "").strip()
    if provider not in PROVIDERS:
        provider = PROVIDER_NONE
    api_key = load_api_key(
        data_dir,
        storage_mode=str(raw.get("api_key_storage") or "").strip(),
        sealed_value=str(raw.get("api_key_enc") or "").strip(),
        legacy_plaintext=str(raw.get("api_key") or "").strip(),
    )
    return ModelSettings(
        provider=provider,
        model=str(raw.get("model") or "").strip(),
        base_url=str(raw.get("base_url") or "").strip(),
        api_key=api_key,
    )


def load_settings(data_dir: Path | str) -> ModelSettings:
    """Load the saved choice; missing/damaged means unset."""
    folder = Path(data_dir)
    try:
        text = settings_path(folder).read_text(encoding="utf-8")
        return _clean(json.loads(text), folder)
    except (OSError, ValueError):
        return ModelSettings()


def _payload(folder: Path, settings: ModelSettings) -> dict[str, str]:
    """Return the on-disk JSON shape (never containing plaintext keys)."""
    storage_mode, sealed = store_api_key(folder, settings.api_key)
    data: dict[str, str] = {
        "provider": settings.provider,
        "model": settings.model,
        "base_url": settings.base_url,
        "api_key_storage": storage_mode,
    }
    if sealed:
        data["api_key_enc"] = sealed
    return data


def _write_tmp(folder: Path, settings: ModelSettings) -> str:
    """Write *settings* to an owner-only temp file; return it."""
    body = _payload(folder, settings)
    handle, tmp_name = tempfile.mkstemp(dir=folder, suffix=".tmp")
    os.fchmod(handle, 0o600)
    with os.fdopen(handle, "w", encoding="utf-8") as stream:
        json.dump(body, stream, indent=2)
    return tmp_name


def save_settings(
    data_dir: Path | str, settings: ModelSettings
) -> ModelSettings:
    """Save *settings* owner-only (0600) and return it."""
    folder = Path(data_dir)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    tmp_name = _write_tmp(folder, settings)
    try:
        target = settings_path(folder)
        os.replace(tmp_name, target)
        os.chmod(target, 0o600)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return settings


def public_view(
    settings: ModelSettings, env_managed: bool = False
) -> dict[str, object]:
    """Return the key-free view of *settings* for the UI."""
    return {
        "provider": settings.provider,
        "model": settings.model,
        "base_url": settings.base_url,
        "has_api_key": bool(settings.api_key.strip()),
        "configured": env_managed or settings.configured,
        "env_managed": env_managed,
    }


__all__ = [
    "DEFAULT_AIRUNNER_BASE_URL",
    "DEFAULT_OLLAMA_BASE_URL",
    "MODEL_SETTINGS_FILENAME",
    "PROVIDERS",
    "PROVIDER_AIRUNNER",
    "PROVIDER_NONE",
    "PROVIDER_OLLAMA",
    "PROVIDER_OPENROUTER",
    "ModelSettings",
    "load_settings",
    "public_view",
    "save_settings",
    "settings_path",
]
