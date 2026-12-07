"""Post-quantum hybrid sealed embeddings (ML-KEM-1024 + AES-256-GCM).

Replaces approximate TenSEAL CKKS (IND-CPA-only) with NIST FIPS 203
ML-KEM-1024 (CNSA 2.0) key encapsulation paired with HKDF-SHA256 and
AES-256-GCM authenticated encryption (IND-CCA2).

Wire formats:
- Public context:  ``b"AIRPQ1P\\x00" + mlkem1024_public_raw (1568B)``
- Secret context:  ``b"AIRPQ1S\\x00" + mlkem1024_seed_raw (64B)``
- Sealed vector:   ``b"AIREMB1\\x00" + uint16(len(kem_ct)) + kem_ct``
                   ``+ nonce (12B) + aes_256_gcm_ct``
- Sealed scalar:   ``b"AIRSCL1\\x00" + nonce (12B) + aes_256_gcm_ct``
"""

from __future__ import annotations

import os
import struct

import numpy as np
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.mlkem import (
    MLKEM1024PrivateKey,
    MLKEM1024PublicKey,
)
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from airunner_engine.utils.crypto.aead import (
    PURPOSE_PQ_EMBEDDING,
    derive_subkey_from_bytes,
)
from airunner_engine.utils.crypto.data_encryption import DataEncryptionError

PQ_PUBLIC_MAGIC = b"AIRPQ1P\x00"
PQ_SECRET_MAGIC = b"AIRPQ1S\x00"
PQ_VECTOR_MAGIC = b"AIREMB1\x00"
PQ_SCALAR_MAGIC = b"AIRSCL1\x00"

_SCALAR_PURPOSE = b"airunner:pq-scalar:v1"
_NONCE_LEN = 12
_TAG_LEN = 16
_HEADER_LEN = len(PQ_VECTOR_MAGIC) + 2


def is_pq_public_bytes(data: bytes) -> bool:
    """Return True when *data* is a serialized ML-KEM-1024 public context."""
    return isinstance(data, (bytes, bytearray)) and data.startswith(
        PQ_PUBLIC_MAGIC
    )


def is_pq_secret_bytes(data: bytes) -> bool:
    """Return True when *data* is a serialized ML-KEM-1024 secret context."""
    return isinstance(data, (bytes, bytearray)) and data.startswith(
        PQ_SECRET_MAGIC
    )


def is_pq_vector_bytes(data: bytes) -> bool:
    """Return True when *data* is an ML-KEM-1024 sealed embedding vector."""
    return isinstance(data, (bytes, bytearray)) and data.startswith(
        PQ_VECTOR_MAGIC
    )


def is_pq_scalar_bytes(data: bytes) -> bool:
    """Return True when *data* is an authenticated PQ dot-product scalar."""
    return isinstance(data, (bytes, bytearray)) and data.startswith(
        PQ_SCALAR_MAGIC
    )


def seal_pq_scalar(score: float, scalar_key: bytes) -> bytes:
    """Authenticate and encrypt a computed dot-product scalar."""
    nonce = os.urandom(_NONCE_LEN)
    payload = struct.pack("<d", float(score))
    ct = AESGCM(scalar_key).encrypt(nonce, payload, PQ_SCALAR_MAGIC)
    return PQ_SCALAR_MAGIC + nonce + ct


class PqEmbeddingContext:
    """ML-KEM-1024 + AES-256-GCM context for sealed embedding vectors."""

    def __init__(
        self,
        *,
        public_key: MLKEM1024PublicKey | None = None,
        private_key: MLKEM1024PrivateKey | None = None,
    ) -> None:
        if public_key is None and private_key is None:
            raise ValueError("Provide a public_key or private_key")
        self._private_key = private_key
        self._public_key = (
            public_key if public_key is not None else private_key.public_key()
        )

    @classmethod
    def generate_pair(
        cls,
    ) -> tuple[PqEmbeddingContext, PqEmbeddingContext]:
        """Generate a fresh ``(public_context, secret_context)`` pair."""
        private_key = MLKEM1024PrivateKey.generate()
        public_ctx = cls(public_key=private_key.public_key())
        secret_ctx = cls(private_key=private_key)
        return public_ctx, secret_ctx

    @property
    def has_secret_key(self) -> bool:
        """Return True when this context holds the ML-KEM-1024 secret key."""
        return self._private_key is not None

    def serialize(
        self, *, save_secret_key: bool = False, **_kwargs: object
    ) -> bytes:
        """Serialize public key (default) or secret seed bytes."""
        if save_secret_key:
            if self._private_key is None:
                raise DataEncryptionError(
                    "Cannot serialize secret key from a public PQ context"
                )
            return PQ_SECRET_MAGIC + self._private_key.private_bytes_raw()
        return PQ_PUBLIC_MAGIC + self._public_key.public_bytes_raw()

    @classmethod
    def from_public_bytes(cls, data: bytes) -> PqEmbeddingContext:
        """Deserialize a public-only ML-KEM-1024 embedding context."""
        if not is_pq_public_bytes(data):
            raise DataEncryptionError("Invalid PQ public context magic")
        raw_pub = bytes(data[len(PQ_PUBLIC_MAGIC):])
        try:
            pub = MLKEM1024PublicKey.from_public_bytes(raw_pub)
        except Exception as exc:
            raise DataEncryptionError(
                "Malformed ML-KEM-1024 public key"
            ) from exc
        return cls(public_key=pub)

    @classmethod
    def from_secret_bytes(cls, data: bytes) -> PqEmbeddingContext:
        """Deserialize a secret ML-KEM-1024 embedding context from seed."""
        if not is_pq_secret_bytes(data):
            raise DataEncryptionError("Invalid PQ secret context magic")
        raw_seed = bytes(data[len(PQ_SECRET_MAGIC):])
        try:
            priv = MLKEM1024PrivateKey.from_seed_bytes(raw_seed)
        except Exception as exc:
            raise DataEncryptionError(
                "Malformed ML-KEM-1024 secret seed"
            ) from exc
        return cls(private_key=priv)

    def scalar_key(self) -> bytes:
        """Return a per-context 256-bit key for intermediate dot scalars."""
        if self._private_key is None:
            raise DataEncryptionError(
                "Scalar key requires a PQ secret context"
            )
        return derive_subkey_from_bytes(
            self._private_key.private_bytes_raw(), _SCALAR_PURPOSE
        )

    def seal_vector(self, normalized_vector: np.ndarray) -> bytes:
        """Encrypt an L2-normalized vector under ML-KEM-1024 + AES-256-GCM."""
        shared_secret, kem_ct = self._public_key.encapsulate()
        nonce = os.urandom(_NONCE_LEN)
        sym_key = derive_subkey_from_bytes(
            shared_secret, PURPOSE_PQ_EMBEDDING, salt=nonce
        )
        header = PQ_VECTOR_MAGIC + struct.pack(">H", len(kem_ct)) + kem_ct
        raw_vec = np.asarray(normalized_vector, dtype="<f8").tobytes()
        ciphertext = AESGCM(sym_key).encrypt(nonce, raw_vec, header)
        return header + nonce + ciphertext

    def open_vector(self, data: bytes) -> np.ndarray:
        """Decapsulate and authenticate a sealed embedding vector."""
        if self._private_key is None:
            raise DataEncryptionError(
                "Cannot decrypt embedding with a public-only PQ context"
            )
        if not is_pq_vector_bytes(data) or len(data) < _HEADER_LEN:
            raise DataEncryptionError("Invalid PQ embedding ciphertext")
        (kem_len,) = struct.unpack(
            ">H", data[len(PQ_VECTOR_MAGIC):_HEADER_LEN]
        )
        header_end = _HEADER_LEN + kem_len
        if len(data) < header_end + _NONCE_LEN + _TAG_LEN:
            raise DataEncryptionError("Truncated PQ embedding ciphertext")
        header = bytes(data[:header_end])
        kem_ct = bytes(data[_HEADER_LEN:header_end])
        nonce = bytes(data[header_end:header_end + _NONCE_LEN])
        ciphertext = bytes(data[header_end + _NONCE_LEN:])
        try:
            shared_secret = self._private_key.decapsulate(kem_ct)
            sym_key = derive_subkey_from_bytes(
                shared_secret, PURPOSE_PQ_EMBEDDING, salt=nonce
            )
            plaintext = AESGCM(sym_key).decrypt(nonce, ciphertext, header)
        except (ValueError, InvalidTag) as exc:
            raise DataEncryptionError(
                "PQ embedding authentication or decapsulation failed"
            ) from exc
        if len(plaintext) % 8 != 0:
            raise DataEncryptionError("Corrupted PQ embedding payload size")
        return np.frombuffer(plaintext, dtype="<f8").copy()

    def open_scalar(self, data: bytes) -> float:
        """Decrypt and verify an authenticated PQ dot-product scalar."""
        if not is_pq_scalar_bytes(data):
            raise DataEncryptionError("Invalid PQ scalar ciphertext")
        body = bytes(data[len(PQ_SCALAR_MAGIC):])
        if len(body) < _NONCE_LEN + _TAG_LEN:
            raise DataEncryptionError("Truncated PQ scalar ciphertext")
        nonce, ct = body[:_NONCE_LEN], body[_NONCE_LEN:]
        try:
            raw = AESGCM(self.scalar_key()).decrypt(
                nonce, ct, PQ_SCALAR_MAGIC
            )
        except InvalidTag as exc:
            raise DataEncryptionError(
                "PQ scalar authentication failed"
            ) from exc
        return float(struct.unpack("<d", raw)[0])


__all__ = [
    "PQ_PUBLIC_MAGIC",
    "PQ_SCALAR_MAGIC",
    "PQ_SECRET_MAGIC",
    "PQ_VECTOR_MAGIC",
    "PqEmbeddingContext",
    "is_pq_public_bytes",
    "is_pq_scalar_bytes",
    "is_pq_secret_bytes",
    "is_pq_vector_bytes",
    "seal_pq_scalar",
]
