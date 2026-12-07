"""Service-owned keyring and symmetric encryption helpers.

New encryptions use versioned HKDF-SHA256 + AES-256-GCM (``air2:``).
Decryption supports both v2 AEAD tokens and legacy Fernet tokens
across every configured key in the keyring.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from airunner_engine.utils.crypto.aead import (
    PURPOSE_COLUMN_AEAD,
    aead_decrypt,
    aead_encrypt,
    is_aead_v2,
)

logger = logging.getLogger(__name__)


class DataEncryptionError(RuntimeError):
    """Raised when key lookup, encryption, or decryption fails."""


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
    """Return a new 256-bit base64url key string."""
    return Fernet.generate_key().decode("utf-8")


@dataclass(frozen=True)
class Keyring:
    """Active encryption key plus all keys eligible for decryption."""

    encrypt_key: bytes
    decrypt_keys: tuple[bytes, ...]

    def fernet_for_encrypt(self) -> Fernet:
        return Fernet(self.encrypt_key)

    def fernet_for_decrypt(self) -> Iterable[Fernet]:
        for key in self.decrypt_keys:
            yield Fernet(key)


def get_keyring(required: bool = True) -> Keyring | None:
    """Build a keyring from ``AIRUNNER_DATA_ENCRYPTION_KEYS``."""
    raw = (os.environ.get("AIRUNNER_DATA_ENCRYPTION_KEYS") or "").strip()
    keys = _parse_keys(raw)
    if not keys:
        if required:
            raise DataEncryptionError(
                "AIRUNNER_DATA_ENCRYPTION_KEYS is not set; "
                "refusing to store encrypted user data"
            )
        return None
    return Keyring(encrypt_key=keys[0], decrypt_keys=tuple(keys))


def encrypt_bytes(data: bytes, aad: bytes = b"") -> bytes:
    """Encrypt *data* under the keyring's primary key (AES-256-GCM)."""
    if data is None:
        raise DataEncryptionError("encrypt_bytes received None")
    keyring = get_keyring(required=True)
    assert keyring is not None
    try:
        return aead_encrypt(
            data, keyring.encrypt_key, PURPOSE_COLUMN_AEAD, aad=aad
        )
    except Exception as exc:
        raise DataEncryptionError("Encryption failed") from exc


def _decrypt_one(
    token: bytes, key: bytes, aad: bytes
) -> bytes | None:
    """Try decrypting *token* with one key; return None on mismatch."""
    if is_aead_v2(token):
        try:
            return aead_decrypt(
                token, key, PURPOSE_COLUMN_AEAD, aad=aad
            )
        except ValueError:
            return None
    try:
        return Fernet(key).decrypt(token)
    except (InvalidToken, ValueError):
        return None


def decrypt_bytes(token: bytes, aad: bytes = b"") -> bytes:
    """Decrypt a v2 AEAD or legacy Fernet payload with the keyring."""
    if token is None:
        raise DataEncryptionError("decrypt_bytes received None")
    keyring = get_keyring(required=True)
    assert keyring is not None

    for key in keyring.decrypt_keys:
        plain = _decrypt_one(token, key, aad)
        if plain is not None:
            return plain

    raise DataEncryptionError(
        "Failed to decrypt payload with provided keys"
    )


def is_encryption_active() -> bool:
    """Return True when AIRUNNER_DATA_ENCRYPTION_KEYS is configured."""
    return get_keyring(required=False) is not None


# ── Persistent edge/local key ────────────────────────────────────


_EDGE_KEY_FILENAME = "fernet_edge.key"
_edge_keyring: Keyring | None = None


def _create_edge_key(key_path: Path) -> bytes:
    """Atomically create an owner-only (0600) persistent edge key."""
    key_bytes = Fernet.generate_key()
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    try:
        descriptor = os.open(key_path, flags, 0o600)
    except FileExistsError:
        return key_path.read_text(encoding="ascii").strip().encode("ascii")
    os.fchmod(descriptor, 0o600)
    with os.fdopen(descriptor, "w", encoding="ascii") as stream:
        stream.write(key_bytes.decode("ascii"))
        stream.flush()
        os.fsync(stream.fileno())
    logger.warning(
        "Generated new persistent edge encryption key file "
        "at %s; back it up with the data it protects",
        key_path,
    )
    return key_bytes


def _load_or_create_edge_key(key_path: Path) -> bytes | None:
    """Read the edge key, atomically creating it on first use."""
    try:
        key_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if key_path.exists():
            raw = key_path.read_text(encoding="ascii").strip()
            return raw.encode("ascii")
        return _create_edge_key(key_path)
    except OSError as exc:
        logger.warning(
            "Failed to load or create edge key file at %s: %s",
            key_path,
            exc,
        )
        return None


def get_edge_keyring() -> Keyring | None:
    """Return a persistent keyring for single-tenant edge/desktop."""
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
    _edge_keyring = Keyring(
        encrypt_key=key_bytes, decrypt_keys=(key_bytes,)
    )
    return _edge_keyring


def _reset_edge_keyring_for_tests() -> None:
    """Clear the cached edge keyring (test-only)."""
    global _edge_keyring
    _edge_keyring = None
