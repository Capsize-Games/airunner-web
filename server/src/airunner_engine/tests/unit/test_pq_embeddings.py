"""Unit tests for post-quantum ML-KEM-1024 + AES-256-GCM sealed embeddings.

Verifies exact float64 round-trip and dot products, IND-CCA2 tamper
rejection, HKDF secret-context wrapping, fhe_cache population, and
backward compatibility with legacy TenSEAL CKKS rows.
"""

from __future__ import annotations

import base64
import math
import os
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from airunner_engine.utils.crypto.aead import AEAD_V2_PREFIX
from airunner_engine.utils.crypto.data_encryption import DataEncryptionError
from airunner_engine.utils.crypto.fhe_cache import (
    fhe_cache_evict,
    fhe_cache_get,
)
from airunner_engine.utils.crypto.fhe_helpers import (
    EMBEDDING_DIM,
    compute_encrypted_dot_product,
    decrypt_embedding,
    decrypt_scalar,
    deserialize_ciphertext,
    encrypt_embedding,
    generate_fhe_context,
    generate_legacy_ckks_context,
    l2_normalize,
    public_context_from_bytes,
    secret_context_from_bytes,
)
from airunner_engine.utils.crypto.fhe_key_wrap import (
    unwrap_secret_context,
    wrap_secret_context,
)
from airunner_engine.utils.crypto.fhe_search import fhe_similarity_rank
from airunner_engine.utils.crypto.pq_embeddings import (
    PQ_PUBLIC_MAGIC,
    PQ_SECRET_MAGIC,
    PQ_VECTOR_MAGIC,
    PqEmbeddingContext,
)
from airunner_engine.utils.crypto.user_envelope import generate_dek


def _unit_vec(seed: int) -> np.ndarray:
    rng = np.random.RandomState(seed)
    return l2_normalize(rng.randn(EMBEDDING_DIM).astype(np.float64).tolist())


class TestPqSealedEmbeddings:
    """ML-KEM-1024 + AES-256-GCM sealed embedding behavior."""

    def test_generate_uses_mlkem1024_and_exact_round_trip(self) -> None:
        pub, sec = generate_fhe_context()
        assert isinstance(pub, PqEmbeddingContext)
        assert isinstance(sec, PqEmbeddingContext)
        assert not pub.has_secret_key
        assert sec.has_secret_key

        pub_bytes = pub.serialize()
        sec_bytes = sec.serialize(save_secret_key=True)
        assert pub_bytes.startswith(PQ_PUBLIC_MAGIC)
        assert sec_bytes.startswith(PQ_SECRET_MAGIC)

        pub2 = public_context_from_bytes(pub_bytes)
        sec2 = secret_context_from_bytes(sec_bytes)
        vec = _unit_vec(11)
        query = _unit_vec(22)

        ct = encrypt_embedding(vec, pub2)
        assert ct.startswith(PQ_VECTOR_MAGIC)
        dec = decrypt_embedding(ct, sec2)
        assert dec is not None
        assert np.allclose(vec, np.array(dec), atol=1e-12)

        ct_vec = deserialize_ciphertext(ct, sec2)
        enc_scalar = compute_encrypted_dot_product(ct_vec, query)
        score = decrypt_scalar(enc_scalar, sec2)
        assert math.isclose(score, float(np.dot(vec, query)), abs_tol=1e-12)

    def test_tampered_ciphertext_or_wrong_key_rejected(self) -> None:
        pub, sec = generate_fhe_context()
        _other_pub, other_sec = generate_fhe_context()
        ct = encrypt_embedding(_unit_vec(7), pub)

        # Bit-flip inside KEM ciphertext (header/AAD) and inside GCM payload.
        flipped_kem = bytearray(ct)
        flipped_kem[20] ^= 0xFF
        with pytest.raises(DataEncryptionError):
            sec.open_vector(bytes(flipped_kem))

        flipped_ct = bytearray(ct)
        flipped_ct[-5] ^= 0xFF
        with pytest.raises(DataEncryptionError):
            sec.open_vector(bytes(flipped_ct))

        with pytest.raises(DataEncryptionError):
            other_sec.open_vector(ct)

    def test_wrap_uses_v2_hkdf_and_legacy_ckks_still_works(self) -> None:
        dek = generate_dek()
        _pub, sec = generate_fhe_context()
        wrapped = wrap_secret_context(sec, dek)
        assert wrapped.startswith(AEAD_V2_PREFIX)
        unwrapped = unwrap_secret_context(wrapped, dek)
        assert isinstance(unwrapped, PqEmbeddingContext)
        assert unwrapped.has_secret_key

        # Legacy TenSEAL CKKS + raw-DEK AES-GCM wrap remains readable.
        ckks_pub, ckks_sec = generate_legacy_ckks_context()
        raw_ckks = ckks_sec.serialize(
            save_secret_key=True,
            save_galois_keys=True,
            save_relin_keys=True,
            save_public_key=False,
        )
        nonce = os.urandom(12)
        legacy_wrap = nonce + AESGCM(base64.urlsafe_b64decode(dek)).encrypt(
            nonce, raw_ckks, None
        )
        restored = unwrap_secret_context(legacy_wrap, dek)
        vec = _unit_vec(3)
        ct_ckks = encrypt_embedding(vec, ckks_pub)
        dec = decrypt_embedding(ct_ckks, restored)
        assert dec is not None
        assert math.isclose(
            float(np.dot(dec, vec)), 1.0, abs_tol=1e-3
        )

    def test_similarity_rank_populates_fhe_cache(self) -> None:
        dek = generate_dek()
        pub, sec = generate_fhe_context()
        vec = _unit_vec(5)
        ct = encrypt_embedding(vec, pub)
        wrapped = wrap_secret_context(sec, dek)

        mock_fkm = MagicMock()
        mock_row = MagicMock(secret_key_wrapped=wrapped)
        mock_query = mock_fkm.objects.query.return_value
        mock_query.filter.return_value.first.return_value = mock_row
        fhe_cache_evict(888)
        with patch(
            "airunner_engine.database.models.fhe_key_material.FheKeyMaterial",
            mock_fkm,
        ), patch(
            "airunner_engine.utils.crypto.dek_cache.get_user_dek",
            return_value=dek,
        ):
            ranked = fhe_similarity_rank(
                [{"id": 1, "enc": ct}],
                get_ciphertext=lambda r: r["enc"],
                account_id=888,
                normalized_query=vec.tolist(),
                top_k=1,
            )
        assert len(ranked) == 1
        assert math.isclose(ranked[0][1], 1.0, abs_tol=1e-12)
        assert fhe_cache_get(888) is not None
        fhe_cache_evict(888)
