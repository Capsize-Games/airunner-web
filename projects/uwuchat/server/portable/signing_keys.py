"""Owner-local storage for UwUChat instance signing material.

Defaults to NIST FIPS 204 ML-DSA-87 (CNSA 2.0 post-quantum signatures)
while retaining wire-format helpers for legacy Ed25519 keys so existing
pinned peers continue verifying during transition.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from cryptography.hazmat.primitives.asymmetric.mldsa import (
    MLDSA87PrivateKey,
    MLDSA87PublicKey,
)

ALG_MLDSA87 = "ml-dsa-87"
ALG_ED25519 = "ed25519"
PUBLIC_KEY_LENGTHS: dict[str, int] = {
    ALG_MLDSA87: 2592,
    ALG_ED25519: 32,
}
INSTANCE_KEY_FILENAME = "instance-mldsa87.key"

SigningPrivateKey = MLDSA87PrivateKey | Ed25519PrivateKey


def _sync_dir() -> Path:
    """Return the private portability directory under AIRUNNER_BASE_PATH."""
    from airunner_engine.settings import AIRUNNER_BASE_PATH

    path = Path(AIRUNNER_BASE_PATH).expanduser() / "uwuchat-portable-sync"
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.chmod(0o700)
    return path


def load_private_key() -> MLDSA87PrivateKey:
    """Load or atomically create this instance's ML-DSA-87 signing key."""
    path = _sync_dir() / INSTANCE_KEY_FILENAME
    if path.exists():
        path.chmod(0o600)
        return serialization.load_pem_private_key(
            path.read_bytes(), password=None
        )
    _create_key_file(path)
    return serialization.load_pem_private_key(
        path.read_bytes(), password=None
    )


def _create_key_file(path: Path) -> None:
    """Publish complete key bytes atomically; concurrent creators converge."""
    raw = _private_pem()
    descriptor, temporary = tempfile.mkstemp(dir=path.parent)
    try:
        _write_temporary(descriptor, temporary, path, raw)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _private_pem() -> bytes:
    """Generate PKCS8 PEM bytes for a new local ML-DSA-87 key."""
    key = MLDSA87PrivateKey.generate()
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )


def _write_temporary(
    descriptor: int, temporary: str, path: Path, raw: bytes
) -> None:
    """Fsync private bytes before linking without replacing a peer winner."""
    os.fchmod(descriptor, 0o600)
    with os.fdopen(descriptor, "wb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        os.link(temporary, path)
    except FileExistsError:
        return


def algorithm_for_key(key: object) -> str:
    """Return the wire algorithm identifier for a private or public key."""
    if isinstance(key, (MLDSA87PrivateKey, MLDSA87PublicKey)):
        return ALG_MLDSA87
    if isinstance(key, (Ed25519PrivateKey, Ed25519PublicKey)):
        return ALG_ED25519
    raise TypeError(f"Unsupported signing key type: {type(key).__name__}")


def algorithm_for_public_bytes(public_key: bytes) -> str | None:
    """Infer algorithm from raw public-key byte length, or None if invalid."""
    for alg, expected_len in PUBLIC_KEY_LENGTHS.items():
        if len(public_key) == expected_len:
            return alg
    return None


def public_key_bytes(key: SigningPrivateKey) -> bytes:
    """Serialize the public key in raw wire format (ML-DSA-87 or Ed25519)."""
    if isinstance(key, MLDSA87PrivateKey):
        return key.public_key().public_bytes_raw()
    return key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )


def key_id(public_key: bytes) -> str:
    """Identify a public key by its SHA-256 fingerprint."""
    return hashlib.sha256(public_key).hexdigest()


__all__ = [
    "ALG_ED25519",
    "ALG_MLDSA87",
    "INSTANCE_KEY_FILENAME",
    "PUBLIC_KEY_LENGTHS",
    "SigningPrivateKey",
    "algorithm_for_key",
    "algorithm_for_public_bytes",
    "key_id",
    "load_private_key",
    "public_key_bytes",
]
