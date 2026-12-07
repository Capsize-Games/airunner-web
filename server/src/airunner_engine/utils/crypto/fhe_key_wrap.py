"""DEK-wrapped serialization of embedding secret-key contexts.

Wraps serialized secret contexts (ML-KEM-1024 ``PqEmbeddingContext`` or
legacy TenSEAL CKKS) using HKDF-SHA256 + AES-256-GCM (``air2:``) under
the dedicated ``PURPOSE_FHE_WRAP`` subkey, preventing raw DEK key reuse.
Legacy raw-DEK AES-256-GCM blobs remain readable for seamless migration.
"""

from __future__ import annotations

import base64

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from airunner_engine.utils.crypto.aead import (
    PURPOSE_FHE_WRAP,
    aead_decrypt,
    aead_encrypt,
    is_aead_v2,
)
from airunner_engine.utils.crypto.data_encryption import DataEncryptionError
from airunner_engine.utils.crypto.pq_embeddings import PqEmbeddingContext

_WRAP_NONCE_LENGTH = 12
_WRAP_AAD = b"airunner:fhe-secret:v2"


def _serialize_secret_context(context) -> bytes:
    """Serialize a PQ or legacy TenSEAL secret context to bytes."""
    if isinstance(context, PqEmbeddingContext):
        return context.serialize(save_secret_key=True)
    return context.serialize(
        save_secret_key=True,
        save_galois_keys=True,
        save_relin_keys=True,
        save_public_key=False,
    )


def _legacy_unwrap_raw(wrapped: bytes, dek: bytes) -> bytes:
    """Decrypt legacy (pre-v2) raw-DEK AES-256-GCM wrapped secret bytes."""
    if len(wrapped) < _WRAP_NONCE_LENGTH + 16:
        raise DataEncryptionError(
            "Wrapped FHE secret key is too short — may be corrupted"
        )
    nonce = wrapped[:_WRAP_NONCE_LENGTH]
    ciphertext = wrapped[_WRAP_NONCE_LENGTH:]
    cipher = AESGCM(base64.urlsafe_b64decode(dek))
    return cipher.decrypt(nonce, ciphertext, None)


def wrap_secret_context(context, dek: bytes) -> bytes:
    """Encrypt a serialized secret context with a domain-separated DEK key."""
    if not dek:
        raise DataEncryptionError(
            "FHE secret-key wrap requires an active DEK"
        )
    serialized = _serialize_secret_context(context)
    return aead_encrypt(serialized, dek, PURPOSE_FHE_WRAP, aad=_WRAP_AAD)


def unwrap_secret_context(wrapped: bytes, dek: bytes):
    """Decrypt a DEK-wrapped PQ or legacy TenSEAL secret context."""
    if not dek:
        raise DataEncryptionError(
            "FHE secret-key unwrap requires an active DEK"
        )
    if not isinstance(wrapped, (bytes, bytearray)) or len(wrapped) < 16:
        raise DataEncryptionError(
            "Wrapped FHE secret key is too short — may be corrupted"
        )
    raw = bytes(wrapped)
    try:
        if is_aead_v2(raw):
            plaintext = aead_decrypt(
                raw, dek, PURPOSE_FHE_WRAP, aad=_WRAP_AAD
            )
        else:
            plaintext = _legacy_unwrap_raw(raw, dek)
    except DataEncryptionError:
        raise
    except Exception as exc:
        raise DataEncryptionError(
            "Failed to unwrap FHE secret key — DEK may be wrong "
            "or wrapped data is corrupted"
        ) from exc

    from airunner_engine.utils.crypto.fhe_helpers import (
        secret_context_from_bytes,
    )

    try:
        return secret_context_from_bytes(plaintext)
    except Exception as exc:
        raise DataEncryptionError(
            "Failed to deserialize unwrapped FHE secret context"
        ) from exc


__all__ = ["unwrap_secret_context", "wrap_secret_context"]
