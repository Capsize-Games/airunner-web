"""Versioned HKDF-SHA256 + AES-256-GCM authenticated encryption.

Replaces Fernet (AES-128-CBC + HMAC-SHA256) for new writes while
enforcing cryptographic key separation: every caller derives a
purpose-specific 256-bit subkey via HKDF-SHA256 rather than reusing
raw DEK bytes across primitives.
"""

from __future__ import annotations

import base64
import binascii
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

AEAD_V2_PREFIX = b"air2:"
AEAD_V2_PREFIX_TEXT = "air2:"

_NONCE_LENGTH = 12
_TAG_LENGTH = 16
_KEY_LENGTH = 32
_FERNET_B64_LENGTH = 44

# Domain-separated HKDF info labels — never reuse a key across modes.
PURPOSE_COLUMN_AEAD = b"airunner:column-aead:v2"
PURPOSE_DEK_WRAP = b"airunner:dek-wrap:v2"
PURPOSE_DEK_RELAY = b"airunner:dek-relay:v2"
PURPOSE_FHE_WRAP = b"airunner:fhe-wrap:v2"
PURPOSE_ENTITY_INDEX = b"airunner:entity-index:v2"
PURPOSE_LOCAL_SECRET = b"airunner:local-secret:v1"
PURPOSE_PQ_EMBEDDING = b"airunner:pq-embedding:v1"


def raw_master_key(key: bytes) -> bytes:
    """Normalize a 32-byte raw key or 44-byte base64 Fernet key."""
    if not isinstance(key, (bytes, bytearray)):
        raise ValueError("Master key must be bytes")
    raw = bytes(key)
    if len(raw) == _KEY_LENGTH:
        return raw
    if len(raw) == _FERNET_B64_LENGTH:
        try:
            decoded = base64.urlsafe_b64decode(raw)
        except (ValueError, binascii.Error) as exc:
            raise ValueError("Invalid base64 key material") from exc
        if len(decoded) == _KEY_LENGTH:
            return decoded
    raise ValueError(
        "Master key must be 32 raw bytes or a 44-byte Fernet key"
    )


def derive_subkey(
    master_key: bytes,
    purpose: bytes,
    length: int = _KEY_LENGTH,
) -> bytes:
    """Derive a domain-separated subkey via HKDF-SHA256."""
    if not purpose:
        raise ValueError("HKDF purpose label is required")
    ikm = raw_master_key(master_key)
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=length,
        salt=None,
        info=purpose,
    )
    return hkdf.derive(ikm)


def derive_subkey_from_bytes(
    ikm: bytes,
    purpose: bytes,
    length: int = _KEY_LENGTH,
    *,
    salt: bytes | None = None,
) -> bytes:
    """Derive a subkey from arbitrary-length secret bytes via HKDF."""
    if not ikm or not purpose:
        raise ValueError("HKDF input key material and purpose required")
    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=length,
        salt=salt,
        info=purpose,
    )
    return hkdf.derive(ikm)


def is_aead_v2(raw: bytes) -> bool:
    """Return True when *raw* carries the v2 AES-256-GCM prefix."""
    return raw.startswith(AEAD_V2_PREFIX)


def aead_encrypt(
    plaintext: bytes,
    master_key: bytes,
    purpose: bytes,
    aad: bytes = b"",
) -> bytes:
    """Encrypt *plaintext* with HKDF-derived AES-256-GCM + AAD."""
    subkey = derive_subkey(master_key, purpose)
    nonce = os.urandom(_NONCE_LENGTH)
    ciphertext = AESGCM(subkey).encrypt(nonce, plaintext, aad or None)
    encoded = base64.urlsafe_b64encode(nonce + ciphertext)
    return AEAD_V2_PREFIX + encoded


def aead_decrypt(
    token: bytes,
    master_key: bytes,
    purpose: bytes,
    aad: bytes = b"",
) -> bytes:
    """Decrypt and authenticate a v2 HKDF + AES-256-GCM token."""
    if not is_aead_v2(token):
        raise ValueError("Token does not carry v2 AEAD prefix")
    try:
        payload = base64.urlsafe_b64decode(token[len(AEAD_V2_PREFIX):])
    except (ValueError, binascii.Error) as exc:
        raise ValueError("Malformed v2 AEAD token encoding") from exc
    if len(payload) < _NONCE_LENGTH + _TAG_LENGTH:
        raise ValueError("Truncated v2 AEAD token")
    nonce = payload[:_NONCE_LENGTH]
    ciphertext = payload[_NONCE_LENGTH:]
    subkey = derive_subkey(master_key, purpose)
    try:
        return AESGCM(subkey).decrypt(nonce, ciphertext, aad or None)
    except InvalidTag as exc:
        raise ValueError(
            "AEAD authentication failed — wrong key, purpose, or AAD"
        ) from exc


__all__ = [
    "AEAD_V2_PREFIX",
    "AEAD_V2_PREFIX_TEXT",
    "PURPOSE_COLUMN_AEAD",
    "PURPOSE_DEK_RELAY",
    "PURPOSE_DEK_WRAP",
    "PURPOSE_ENTITY_INDEX",
    "PURPOSE_FHE_WRAP",
    "PURPOSE_LOCAL_SECRET",
    "PURPOSE_PQ_EMBEDDING",
    "aead_decrypt",
    "aead_encrypt",
    "derive_subkey",
    "derive_subkey_from_bytes",
    "is_aead_v2",
    "raw_master_key",
]
