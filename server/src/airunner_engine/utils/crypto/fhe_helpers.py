"""Encrypted embedding vector helpers (ML-KEM-1024 default + legacy CKKS).

New accounts use NIST FIPS 203 ML-KEM-1024 + HKDF-SHA256 + AES-256-GCM
(IND-CCA2, CNSA 2.0) via :class:`PqEmbeddingContext`.  Legacy TenSEAL
CKKS contexts and ciphertexts remain fully readable so existing tenant
rows keep working transparently during migration.
"""

from __future__ import annotations

import logging
from typing import Optional

import numpy as np

from airunner_engine.utils.crypto.pq_embeddings import (
    PqEmbeddingContext,
    is_pq_public_bytes,
    is_pq_scalar_bytes,
    is_pq_secret_bytes,
    is_pq_vector_bytes,
    seal_pq_scalar,
)

POLY_MODULUS_DEGREE: int = 8192
COEFF_MOD_BIT_SIZES: list[int] = [60, 40, 40, 60]
GLOBAL_SCALE: int = 2**40
EMBEDDING_DIM: int = 1024

_ts = None


def _tenseal():
    """Return the ``tenseal`` module, importing it lazily for legacy rows."""
    global _ts
    if _ts is None:
        import tenseal as ts

        _ts = ts
    return _ts


def generate_fhe_context() -> tuple[PqEmbeddingContext, PqEmbeddingContext]:
    """Create a fresh post-quantum ML-KEM-1024 embedding key pair."""
    return PqEmbeddingContext.generate_pair()


def generate_legacy_ckks_context() -> tuple:
    """Create a legacy TenSEAL CKKS context pair (compatibility/tests)."""
    ts = _tenseal()
    context = ts.context(
        ts.SCHEME_TYPE.CKKS,
        poly_modulus_degree=POLY_MODULUS_DEGREE,
        coeff_mod_bit_sizes=COEFF_MOD_BIT_SIZES,
    )
    context.global_scale = GLOBAL_SCALE
    context.generate_galois_keys()
    context.generate_relin_keys()
    public_context = context.copy()
    public_context.make_context_public()
    return public_context, context


def public_context_from_bytes(data: bytes):
    """Deserialize a PQ public context or legacy TenSEAL public context."""
    if is_pq_public_bytes(data):
        return PqEmbeddingContext.from_public_bytes(data)
    return _tenseal().context_from(data)


def secret_context_from_bytes(data: bytes):
    """Deserialize a PQ secret context or legacy TenSEAL secret context."""
    if is_pq_secret_bytes(data):
        return PqEmbeddingContext.from_secret_bytes(data)
    return _tenseal().context_from(data)


def l2_normalize(vec: list[float]) -> np.ndarray:
    """Return an L2-normalized float64 numpy array (or zero vector)."""
    arr = np.array(vec, dtype=np.float64)
    norm = np.linalg.norm(arr)
    if norm < 1e-12:
        return arr
    return arr / norm


def encrypt_embedding(
    normalized_vector: np.ndarray,
    public_context,
) -> bytes:
    """Encrypt an L2-normalized embedding vector into ciphertext bytes."""
    if isinstance(public_context, PqEmbeddingContext):
        return public_context.seal_vector(normalized_vector)
    ts = _tenseal()
    ckks_vec = ts.CKKSVector(public_context, normalized_vector.tolist())
    return ckks_vec.serialize()


def deserialize_ciphertext(data: bytes, secret_context):
    """Deserialize a PQ sealed vector or legacy TenSEAL CKKSVector."""
    if isinstance(secret_context, PqEmbeddingContext) or is_pq_vector_bytes(
        data
    ):
        if not isinstance(secret_context, PqEmbeddingContext):
            raise ValueError("PQ ciphertext requires a PQ secret context")
        return (secret_context.open_vector(data), secret_context.scalar_key())
    return _tenseal().CKKSVector.load(secret_context, data)


def compute_encrypted_dot_product(
    ciphertext_vec,
    normalized_query: np.ndarray,
) -> bytes:
    """Compute dot(vector, query) and return a serialized scalar result."""
    if isinstance(ciphertext_vec, tuple) and len(ciphertext_vec) == 2:
        vec, scalar_key = ciphertext_vec
        score = float(np.dot(vec, normalized_query))
        return seal_pq_scalar(score, scalar_key)
    result = ciphertext_vec.dot(normalized_query.tolist())
    return result.serialize()


def decrypt_scalar(encrypted_scalar: bytes, secret_context) -> float:
    """Decrypt a dot-product scalar result back to a Python float."""
    if is_pq_scalar_bytes(encrypted_scalar):
        if not isinstance(secret_context, PqEmbeddingContext):
            raise ValueError("PQ scalar requires a PQ secret context")
        return secret_context.open_scalar(encrypted_scalar)
    vec = _tenseal().CKKSVector.load(secret_context, encrypted_scalar)
    decrypted = vec.decrypt()
    return 0.0 if decrypted is None else float(decrypted[0])


def decrypt_embedding(
    data: bytes,
    secret_context,
) -> Optional[list[float]]:
    """Decrypt an embedding ciphertext back to a plaintext vector."""
    if isinstance(secret_context, PqEmbeddingContext) or is_pq_vector_bytes(
        data
    ):
        if not isinstance(secret_context, PqEmbeddingContext):
            return None
        try:
            return [float(x) for x in secret_context.open_vector(data)]
        except Exception:
            return None
    try:
        vec = _tenseal().CKKSVector.load(secret_context, data)
        result = vec.decrypt()
        return None if result is None else [float(x) for x in result]
    except Exception:
        return None


def check_fhe_available() -> None:
    """Verify ML-KEM-1024 and legacy TenSEAL availability at startup."""
    log = logging.getLogger(__name__)
    try:
        from cryptography.hazmat.primitives.asymmetric.mlkem import (
            MLKEM1024PrivateKey,
        )

        _ = MLKEM1024PrivateKey
        log.info(
            "ML-KEM-1024 (FIPS 203) loaded — post-quantum sealed embedding "
            "search is active"
        )
    except ImportError:
        log.critical(
            "ML-KEM-1024 unavailable in cryptography — post-quantum sealed "
            "embeddings cannot be created."
        )
    try:
        import tenseal
    except ImportError:
        log.critical(
            "The TenSEAL library is not installed in this environment. "
            "Legacy CKKS FHE encrypted-embedding search is unavailable."
        )
        return
    log.info(
        "TenSEAL %s loaded — legacy FHE encrypted-embedding compatibility "
        "is available",
        tenseal.__version__,
    )


__all__ = [
    "COEFF_MOD_BIT_SIZES",
    "EMBEDDING_DIM",
    "GLOBAL_SCALE",
    "POLY_MODULUS_DEGREE",
    "check_fhe_available",
    "compute_encrypted_dot_product",
    "decrypt_embedding",
    "decrypt_scalar",
    "deserialize_ciphertext",
    "encrypt_embedding",
    "generate_fhe_context",
    "generate_legacy_ckks_context",
    "l2_normalize",
    "public_context_from_bytes",
    "secret_context_from_bytes",
]
