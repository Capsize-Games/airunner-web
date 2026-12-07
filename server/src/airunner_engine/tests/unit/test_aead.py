"""Unit tests for HKDF-SHA256 + AES-256-GCM AEAD and AAD binding."""

from __future__ import annotations

import os
import stat

import pytest
from cryptography.fernet import Fernet
from user_encrypted_helpers import patched_keys

from airunner_engine.utils.crypto.aead import (
    PURPOSE_COLUMN_AEAD,
    PURPOSE_DEK_WRAP,
    PURPOSE_FHE_WRAP,
    aead_decrypt,
    aead_encrypt,
    derive_subkey,
)
from airunner_engine.utils.crypto.data_encryption import (
    DataEncryptionError,
    _reset_edge_keyring_for_tests,
    get_edge_keyring,
)
from airunner_engine.utils.crypto.user_encrypted_type import (
    UserEncryptedText,
)
from airunner_engine.utils.crypto.user_envelope import (
    derive_kek,
    generate_dek,
    generate_kdf_salt,
    unwrap_dek,
    wrap_dek,
)


def test_hkdf_domain_separation_yields_distinct_subkeys() -> None:
    """Same master DEK produces distinct keys per cryptographic purpose."""
    dek = generate_dek()
    col_key = derive_subkey(dek, PURPOSE_COLUMN_AEAD)
    fhe_key = derive_subkey(dek, PURPOSE_FHE_WRAP)
    wrap_key = derive_subkey(dek, PURPOSE_DEK_WRAP)
    assert len({col_key, fhe_key, wrap_key}) == 3
    assert all(len(k) == 32 for k in (col_key, fhe_key, wrap_key))


def test_aead_rejects_wrong_purpose_and_tampered_aad() -> None:
    """Ciphertext cannot be decrypted under another purpose or AAD."""
    dek = generate_dek()
    ct = aead_encrypt(
        b"sensitive", dek, PURPOSE_COLUMN_AEAD, aad=b"tbl.col_a"
    )
    assert aead_decrypt(
        ct, dek, PURPOSE_COLUMN_AEAD, aad=b"tbl.col_a"
    ) == b"sensitive"
    with pytest.raises(ValueError):
        aead_decrypt(ct, dek, PURPOSE_FHE_WRAP, aad=b"tbl.col_a")
    with pytest.raises(ValueError):
        aead_decrypt(ct, dek, PURPOSE_COLUMN_AEAD, aad=b"tbl.col_b")


def test_user_encrypted_text_aad_prevents_column_swap() -> None:
    """Ciphertext from one column cannot be transplanted into another."""
    dek = generate_dek()
    col_a = UserEncryptedText("table.col_a")
    col_b = UserEncryptedText("table.col_b")
    with patched_keys(dek=dek, keyring=None, edge=None):
        stored = col_a.process_bind_param("secret", None)
        assert stored is not None and stored.startswith("air2:")
        assert col_a.process_result_value(stored, None) == "secret"
        with pytest.raises(DataEncryptionError):
            col_b.process_result_value(stored, None)


def test_legacy_fernet_dek_wrap_remains_unwrappable() -> None:
    """Pre-v2 Fernet-wrapped DEKs still unwrap; new wraps use air2."""
    import base64

    kek = derive_kek("StrongPassword!99", generate_kdf_salt())
    dek = generate_dek()
    legacy = Fernet(base64.urlsafe_b64encode(kek)).encrypt(dek).decode()
    assert unwrap_dek(legacy, kek) == dek
    modern = wrap_dek(dek, kek)
    assert modern.startswith("air2:")
    assert unwrap_dek(modern, kek) == dek


def test_edge_key_created_atomically_owner_only(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Persistent edge key file is created with strict 0600 mode."""
    monkeypatch.setenv("AIRUNNER_BASE_PATH", str(tmp_path))
    _reset_edge_keyring_for_tests()
    try:
        kr = get_edge_keyring()
        assert kr is not None
        key_file = tmp_path / "fernet_edge.key"
        mode = stat.S_IMODE(os.stat(key_file).st_mode)
        assert mode == 0o600
    finally:
        _reset_edge_keyring_for_tests()
