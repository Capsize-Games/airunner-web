"""Unit tests for Fernet data encryption (data_encryption.py).

Tests encrypt/decrypt round-trip, wrong-key rejection, keyring
construction, and the encrypted_type ORM integration.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterator
from pathlib import Path

import pytest

from airunner_engine.utils.crypto.data_encryption import (
    DataEncryptionError,
    _reset_edge_keyring_for_tests,
    decrypt_bytes,
    encrypt_bytes,
    generate_fernet_key,
    get_edge_keyring,
    get_keyring,
    is_encryption_active,
)

_EDGE_LOGGER = "airunner_engine.utils.crypto.data_encryption"


@pytest.fixture()
def _temp_key(monkeypatch: pytest.MonkeyPatch) -> str:
    """Set a temporary encryption key for the test."""
    key = generate_fernet_key()
    monkeypatch.setenv("AIRUNNER_DATA_ENCRYPTION_KEYS", key)
    return key


# ---------------------------------------------------------------------------
# encrypt / decrypt round-trip
# ---------------------------------------------------------------------------


def test_encrypt_decrypt_round_trip(_temp_key: str) -> None:
    """Encrypt → decrypt preserves the original value."""
    original = b"this is sensitive user data"
    token = encrypt_bytes(original)
    assert token != original, "Ciphertext must differ from plaintext"
    result = decrypt_bytes(token)
    assert result == original


def test_encrypt_produces_different_output_for_same_input(
    _temp_key: str,
) -> None:
    """Two encryptions of the same plaintext produce different tokens
    (Fernet IV is random)."""
    plain = b"repeatable data"
    t1 = encrypt_bytes(plain)
    t2 = encrypt_bytes(plain)
    assert t1 != t2


# ---------------------------------------------------------------------------
# wrong key → loud failure
# ---------------------------------------------------------------------------


def test_decrypt_with_wrong_key_fails(_temp_key: str) -> None:
    """Decryption with a different key raises DataEncryptionError."""
    token = encrypt_bytes(b"secret")
    # Replace with a different key.
    wrong_key = generate_fernet_key()
    os.environ["AIRUNNER_DATA_ENCRYPTION_KEYS"] = wrong_key
    with pytest.raises(DataEncryptionError, match="Failed to decrypt"):
        decrypt_bytes(token)


# ---------------------------------------------------------------------------
# nil / missing key
# ---------------------------------------------------------------------------


def test_encrypt_bytes_refuses_none(_temp_key: str) -> None:
    """encrypt_bytes(None) raises."""
    with pytest.raises(DataEncryptionError):
        encrypt_bytes(None)  # type: ignore[arg-type]


def test_decrypt_bytes_refuses_none(_temp_key: str) -> None:
    """decrypt_bytes(None) raises."""
    with pytest.raises(DataEncryptionError):
        decrypt_bytes(None)  # type: ignore[arg-type]


def test_get_keyring_raises_when_required_and_missing() -> None:
    """get_keyring(required=True) raises when no keys configured."""
    saved = os.environ.pop("AIRUNNER_DATA_ENCRYPTION_KEYS", None)
    try:
        with pytest.raises(DataEncryptionError):
            get_keyring(required=True)
    finally:
        if saved:
            os.environ["AIRUNNER_DATA_ENCRYPTION_KEYS"] = saved


def test_get_keyring_returns_none_when_not_required() -> None:
    """get_keyring(required=False) returns None when no keys configured."""
    saved = os.environ.pop("AIRUNNER_DATA_ENCRYPTION_KEYS", None)
    try:
        assert get_keyring(required=False) is None
    finally:
        if saved:
            os.environ["AIRUNNER_DATA_ENCRYPTION_KEYS"] = saved


# ---------------------------------------------------------------------------
# keyring construction
# ---------------------------------------------------------------------------


def test_keyring_multi_key_decrypt() -> None:
    """A keyring with multiple keys can decrypt with any of them."""
    k1 = generate_fernet_key()
    k2 = generate_fernet_key()
    os.environ["AIRUNNER_DATA_ENCRYPTION_KEYS"] = f"{k1},{k2}"

    # Encrypt with k1 (the first key).
    token = encrypt_bytes(b"multi-key test")

    # Decrypt with the keyring built from both keys.
    result = decrypt_bytes(token)
    assert result == b"multi-key test"


def test_is_encryption_active() -> None:
    """is_encryption_active reflects the presence of keys."""
    saved = os.environ.pop("AIRUNNER_DATA_ENCRYPTION_KEYS", None)
    try:
        assert is_encryption_active() is False
        os.environ["AIRUNNER_DATA_ENCRYPTION_KEYS"] = generate_fernet_key()
        assert is_encryption_active() is True
    finally:
        if saved:
            os.environ["AIRUNNER_DATA_ENCRYPTION_KEYS"] = saved
        else:
            os.environ.pop("AIRUNNER_DATA_ENCRYPTION_KEYS", None)


# ---------------------------------------------------------------------------
# edge keyring: generation and failure are never silent
# ---------------------------------------------------------------------------


@pytest.fixture()
def _edge_base(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[Path]:
    """Point the edge key at a fresh tmp dir; reset the cache."""
    monkeypatch.setenv("AIRUNNER_BASE_PATH", str(tmp_path))
    _reset_edge_keyring_for_tests()
    yield tmp_path
    _reset_edge_keyring_for_tests()


def test_edge_keyring_generation_logs_warning(
    _edge_base: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """First use creates the key file and logs a warning."""
    with caplog.at_level(logging.WARNING, logger=_EDGE_LOGGER):
        keyring = get_edge_keyring()
    assert keyring is not None
    assert (_edge_base / "fernet_edge.key").exists()
    assert "Generated new persistent edge" in caplog.text


def test_edge_keyring_existing_key_does_not_relog(
    _edge_base: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A restart reuses the key without a generation warning."""
    first = get_edge_keyring()
    assert first is not None
    _reset_edge_keyring_for_tests()
    caplog.clear()
    with caplog.at_level(logging.WARNING, logger=_EDGE_LOGGER):
        second = get_edge_keyring()
    assert second is not None
    assert second.encrypt_key == first.encrypt_key
    assert "Generated new persistent edge" not in caplog.text


def test_edge_keyring_oserror_logs_and_returns_none(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """An unwritable base path logs a warning, returns None."""
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory")
    monkeypatch.setenv(
        "AIRUNNER_BASE_PATH", str(blocker / "sub")
    )
    _reset_edge_keyring_for_tests()
    with caplog.at_level(logging.WARNING, logger=_EDGE_LOGGER):
        assert get_edge_keyring() is None
    assert "Failed to load or create edge key" in caplog.text
    _reset_edge_keyring_for_tests()
