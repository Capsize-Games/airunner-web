"""Secure secret storage for Local Node API keys.

Prefers a verified OS keyring backend (SecretService, KWallet, macOS
Keychain, Windows Credential Locker).  When no system keyring is
available (headless Linux / Docker), encrypts secrets at rest with
HKDF-SHA256 + AES-256-GCM (``air2:``) under a dedicated owner-only
(``0o600``) key file so plaintext API keys never land in JSON config.
"""

from __future__ import annotations

import hashlib
import os
import secrets
from pathlib import Path

from airunner_engine.utils.crypto.aead import (
    PURPOSE_LOCAL_SECRET,
    aead_decrypt,
    aead_encrypt,
    is_aead_v2,
)

_KEYRING_SERVICE = "UwUchat Local Node"
_SYSTEM_BACKEND_PREFIXES = (
    "keyring.backends.SecretService",
    "keyring.backends.kwallet",
    "keyring.backends.macOS",
    "keyring.backends.Windows",
)
_KEY_FILENAME = ".local-secret.key"
_API_KEY_AAD = b"local-node:model-api-key:v1"


def _system_keyring():
    """Return the ``keyring`` module when a real OS backend is active."""
    try:
        import keyring

        backend = keyring.get_keyring()
        module = type(backend).__module__
        if float(backend.priority) > 0 and module.startswith(
            _SYSTEM_BACKEND_PREFIXES
        ):
            return keyring
    except Exception:
        pass
    return None


def _keyring_account(data_dir: Path, name: str) -> str:
    """Return a stable, path-scoped keyring account identifier."""
    raw = f"{data_dir.resolve()}\0{name}".encode()
    return hashlib.sha256(raw).hexdigest()


def _load_or_create_local_key(data_dir: Path) -> bytes:
    """Atomically load or create the owner-only 32-byte sealing key."""
    os.makedirs(data_dir, mode=0o700, exist_ok=True)
    path = data_dir / _KEY_FILENAME
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        key = secrets.token_bytes(32)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, "wb") as stream:
                stream.write(key)
                stream.flush()
                os.fsync(stream.fileno())
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return key
    except FileExistsError:
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return path.read_bytes()


def store_api_key(data_dir: Path, api_key: str) -> tuple[str, str]:
    """Store *api_key* securely; return ``(storage_mode, stored_value)``.

    Returns ``("none", "")`` when empty, ``("keyring", "")`` when stored
    in the OS keyring, or ``("aead", "air2:...")`` when sealed on disk.
    """
    cleaned = api_key.strip()
    if not cleaned:
        delete_keyring_api_key(data_dir)
        return "none", ""
    kr = _system_keyring()
    if kr is not None:
        try:
            kr.set_password(
                _KEYRING_SERVICE,
                _keyring_account(data_dir, "model_api_key"),
                cleaned,
            )
            return "keyring", ""
        except Exception:
            pass
    local_key = _load_or_create_local_key(data_dir)
    sealed = aead_encrypt(
        cleaned.encode("utf-8"),
        local_key,
        PURPOSE_LOCAL_SECRET,
        aad=_API_KEY_AAD,
    ).decode("ascii")
    return "aead", sealed


def delete_keyring_api_key(data_dir: Path) -> None:
    """Remove any saved OS-keyring API key for *data_dir*."""
    kr = _system_keyring()
    if kr is None:
        return
    try:
        kr.delete_password(
            _KEYRING_SERVICE,
            _keyring_account(data_dir, "model_api_key"),
        )
    except Exception:
        pass


def load_api_key(
    data_dir: Path,
    *,
    storage_mode: str,
    sealed_value: str,
    legacy_plaintext: str,
) -> str:
    """Retrieve the API key from keyring, AEAD envelope, or legacy JSON."""
    if storage_mode == "keyring":
        kr = _system_keyring()
        if kr is None:
            return ""
        try:
            val = kr.get_password(
                _KEYRING_SERVICE,
                _keyring_account(data_dir, "model_api_key"),
            )
            return (val or "").strip()
        except Exception:
            return ""
    if sealed_value:
        raw = sealed_value.encode("utf-8")
        if is_aead_v2(raw):
            key_path = data_dir / _KEY_FILENAME
            if not key_path.is_file():
                return ""
            try:
                plain = aead_decrypt(
                    raw,
                    key_path.read_bytes(),
                    PURPOSE_LOCAL_SECRET,
                    aad=_API_KEY_AAD,
                )
                return plain.decode("utf-8").strip()
            except Exception:
                return ""
    return legacy_plaintext.strip()


__all__ = ["delete_keyring_api_key", "load_api_key", "store_api_key"]
