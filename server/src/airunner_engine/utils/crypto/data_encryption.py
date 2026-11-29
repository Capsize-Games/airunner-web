from __future__ import annotations

import logging
import os
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger(__name__)


class DataEncryptionError(RuntimeError):
    pass


def _parse_keys(raw: str) -> list[bytes]:
    keys: list[bytes] = []
    for part in (raw or "").split(","):
        key = part.strip()
        if not key:
            continue
        try:
            keys.append(key.encode("utf-8"))
        except UnicodeEncodeError:
            logger.warning("Skipping non-UTF-8 keyring entry")
            continue
    return keys


def generate_fernet_key() -> str:
    """Return a new base64 Fernet key as a string."""
    return Fernet.generate_key().decode("utf-8")


@dataclass(frozen=True)
class Keyring:
    encrypt_key: bytes
    decrypt_keys: tuple[bytes, ...]

    def fernet_for_encrypt(self) -> Fernet:
        return Fernet(self.encrypt_key)

    def fernet_for_decrypt(self) -> Iterable[Fernet]:
        for k in self.decrypt_keys:
            yield Fernet(k)


def get_keyring(required: bool = True) -> Keyring | None:
    """Build a keyring from ``AIRUNNER_DATA_ENCRYPTION_KEYS``.

    The env value is comma-separated Fernet keys (first encrypts).
    If *required* is True and no keys are present, raises.
    """
    raw = (os.environ.get("AIRUNNER_DATA_ENCRYPTION_KEYS") or "").strip()
    keys = _parse_keys(raw)
    if not keys:
        if required:
            raise DataEncryptionError(
                "AIRUNNER_DATA_ENCRYPTION_KEYS is not set; "
                "refusing to store encrypted user data"
            )
        return None

    # First key is used for encrypt; all keys can decrypt.
    return Keyring(encrypt_key=keys[0], decrypt_keys=tuple(keys))


def encrypt_bytes(data: bytes) -> bytes:
    if data is None:
        raise DataEncryptionError("encrypt_bytes received None")
    keyring = get_keyring(required=True)
    assert keyring is not None
    return keyring.fernet_for_encrypt().encrypt(data)


def decrypt_bytes(token: bytes) -> bytes:
    if token is None:
        raise DataEncryptionError("decrypt_bytes received None")
    keyring = get_keyring(required=True)
    assert keyring is not None

    last_err: Exception | None = None
    for f in keyring.fernet_for_decrypt():
        try:
            return f.decrypt(token)
        except InvalidToken as exc:
            last_err = exc
            continue

    raise DataEncryptionError(
        "Failed to decrypt payload with provided keys"
    ) from last_err


def is_encryption_active() -> bool:
    """Return True when AIRUNNER_DATA_ENCRYPTION_KEYS is configured.

    Use this to short-circuit ILIKE/substring queries that cannot
    match against Fernet-encrypted ciphertext columns.
    """
    return get_keyring(required=False) is not None


# ── Persistent edge/local key ────────────────────────────────────


_EDGE_KEY_FILENAME = "fernet_edge.key"
_edge_keyring: Keyring | None = None


def _create_edge_key(key_path: Path) -> bytes:
    """Generate, persist, and log a new persistent edge key."""
    key_bytes = Fernet.generate_key()
    key_path.write_text(key_bytes.decode("ascii"))
    # Restrictive permissions — key file is a secret.
    key_path.chmod(0o600)
    logger.warning(
        "Generated new persistent edge encryption key file "
        "at %s; back it up with the data it protects",
        key_path,
    )
    return key_bytes


def _load_or_create_edge_key(key_path: Path) -> bytes | None:
    """Read the edge key, creating it on first use."""
    try:
        key_path.parent.mkdir(parents=True, exist_ok=True)
        if key_path.exists():
            raw = key_path.read_text().strip()
            return raw.encode("ascii")
        return _create_edge_key(key_path)
    except OSError as exc:
        logger.warning(
            "Failed to load or create edge key file "
            "at %s: %s",
            key_path,
            exc,
        )
        return None


def get_edge_keyring() -> Keyring | None:
    """Return a persistent keyring for edge/desktop use.

    Generated once under ``AIRUNNER_BASE_PATH`` (warning-logged),
    then reused. ``None`` when the base path is unset: cloud and
    multi-tenant deployments must use a per-user DEK instead.
    """
    global _edge_keyring
    if _edge_keyring is not None:
        return _edge_keyring
    base = os.environ.get("AIRUNNER_BASE_PATH", "").strip()
    if not base:
        return None
    key_path = Path(base) / _EDGE_KEY_FILENAME
    key_bytes = _load_or_create_edge_key(key_path)
    if key_bytes is None:
        return None
    _edge_keyring = Keyring(encrypt_key=key_bytes, decrypt_keys=(key_bytes,))
    return _edge_keyring


def _reset_edge_keyring_for_tests() -> None:
    """Clear the cached edge keyring (test-only)."""
    global _edge_keyring
    _edge_keyring = None
