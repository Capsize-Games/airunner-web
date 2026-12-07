"""Shared, table-agnostic encrypted embedding candidate scoring.

Supports both post-quantum ML-KEM-1024 + AES-256-GCM sealed embeddings
(fast exact dot product in RAM) and legacy TenSEAL CKKS ciphertexts.
Populates the in-process secret-context cache on miss so repeated queries
avoid repeated DB lookups and unwraps, while logout/reset/delete evict it.
"""

from __future__ import annotations

import logging
from typing import Any, Callable

import numpy as np

from airunner_engine.utils.crypto.pq_embeddings import (
    PqEmbeddingContext,
    is_pq_vector_bytes,
)

logger = logging.getLogger(__name__)

# Keep FHE_CANDIDATE_CAP = 100 for backward-compatible callers/tests;
# PQ sealed scoring supports much larger candidate pools cleanly.
FHE_CANDIDATE_CAP: int = 100
PQ_EMBEDDING_CANDIDATE_CAP: int = 1000


def _resolve_secret_context(account_id: int):
    """Fetch cached secret context or unwrap from DB and populate cache."""
    from airunner_engine.database.models.fhe_key_material import FheKeyMaterial
    from airunner_engine.utils.crypto.dek_cache import get_user_dek
    from airunner_engine.utils.crypto.fhe_cache import (
        fhe_cache_get,
        fhe_cache_set,
    )
    from airunner_engine.utils.crypto.fhe_key_wrap import unwrap_secret_context

    secret_ctx = fhe_cache_get(account_id)
    if secret_ctx is not None:
        return secret_ctx
    row = (
        FheKeyMaterial.objects.query()
        .filter(FheKeyMaterial.account_id == account_id)
        .first()
    )
    if row is None:
        logger.warning(
            "No FHE/PQ key material for account %d — skipping search",
            account_id,
        )
        return None
    dek = get_user_dek()
    if dek is None:
        logger.warning(
            "No DEK available for account %d — skipping encrypted search",
            account_id,
        )
        return None
    secret_ctx = unwrap_secret_context(row.secret_key_wrapped, dek)
    fhe_cache_set(account_id, secret_ctx)
    return secret_ctx


def _score_candidate(
    ciphertext: bytes, secret_ctx, query_arr: np.ndarray
) -> float:
    """Score one encrypted embedding vector against *query_arr*."""
    if isinstance(secret_ctx, PqEmbeddingContext) and is_pq_vector_bytes(
        ciphertext
    ):
        vec = secret_ctx.open_vector(ciphertext)
        return float(np.dot(vec, query_arr))
    from airunner_engine.utils.crypto.fhe_helpers import (
        compute_encrypted_dot_product,
        decrypt_scalar,
        deserialize_ciphertext,
    )

    ct_vec = deserialize_ciphertext(ciphertext, secret_ctx)
    enc_scalar = compute_encrypted_dot_product(ct_vec, query_arr)
    return decrypt_scalar(enc_scalar, secret_ctx)


def fhe_similarity_rank(
    candidates: list[Any],
    get_ciphertext: Callable[[Any], bytes | None],
    account_id: int,
    normalized_query: list[float],
    top_k: int,
) -> list[tuple[Any, float]]:
    """Score *candidates* via encrypted dot-product, return top-k sorted."""
    if top_k <= 0:
        return []
    secret_ctx = _resolve_secret_context(account_id)
    if secret_ctx is None:
        return []

    query_arr = np.array(normalized_query, dtype=np.float64)
    scored: list[tuple[Any, float]] = []
    for candidate in candidates:
        ciphertext = get_ciphertext(candidate)
        if ciphertext is None:
            continue
        try:
            score = _score_candidate(ciphertext, secret_ctx, query_arr)
            scored.append((candidate, score))
        except Exception as exc:
            logger.error("Encrypted embedding scoring failed: %s", exc)
            continue
    scored.sort(key=lambda x: x[1], reverse=True)
    return scored[:top_k]


__all__ = [
    "FHE_CANDIDATE_CAP",
    "PQ_EMBEDDING_CANDIDATE_CAP",
    "fhe_similarity_rank",
]
