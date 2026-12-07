"""Fallback, edge-key, and legacy-read tests for the type.

Split from test_user_encrypted_type.py: no-global-fallback
writes (card A3), single-tenant edge-key writes, DEK envelope
round-trips, and legacy global-key reads.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest
from cryptography.fernet import Fernet
from user_encrypted_helpers import (
    TYPE_MODULE,
    make_keyring,
    make_type,
    patched_keys,
)

from airunner_engine.utils.crypto.data_encryption import (
    DataEncryptionError,
)


class TestNoGlobalFallbackWrite:
    """Writes without a DEK must not use global/edge keys when
    a global keyring is configured (card A3)."""

    def test_write_without_dek_raises_with_global_keyring(
        self,
    ) -> None:
        """No DEK + global keyring configured: raise."""
        col = make_type()
        with patched_keys(
            dek=None,
            keyring=make_keyring(Fernet.generate_key()),
            edge=make_keyring(Fernet.generate_key()),
        ), pytest.raises(
            DataEncryptionError, match="no per-user DEK"
        ):
            col.process_bind_param("secret", None)

    def test_write_without_dek_raises_for_json_value(
        self,
    ) -> None:
        """Same fail-closed rule for JSON values."""
        col = make_type()
        with patched_keys(
            dek=None,
            keyring=make_keyring(Fernet.generate_key()),
        ), pytest.raises(
            DataEncryptionError, match="global keyring"
        ):
            col.process_bind_param({"k": "v"}, None)


class TestEdgeKeyWriteWarns:
    """Edge-key writes stay possible but warn every time."""

    def test_edge_key_write_warns_and_encrypts(self) -> None:
        """Edge write encrypts with v2 AES-256-GCM and logs warning."""
        from airunner_engine.utils.crypto.user_encrypted_codec import (
            decrypt_with_key,
        )

        edge_key = Fernet.generate_key()
        col = make_type()
        with patched_keys(
            dek=None,
            keyring=None,
            edge=make_keyring(edge_key),
        ), patch(f"{TYPE_MODULE}.logger") as mock_logger:
            stored = col.process_bind_param("desktop secret", None)
        assert stored is not None
        assert stored.startswith("air2:")
        plain = decrypt_with_key(stored.encode("utf-8"), edge_key)
        assert plain == b"desktop secret"
        calls = mock_logger.warning.call_args_list
        warnings = [str(call) for call in calls]
        assert any("edge key" in text for text in warnings)


class TestDekEnvelopeRoundTrip:
    """Envelope (per-user DEK) write/read round-trips exactly."""

    def test_string_round_trip(self) -> None:
        """A string encrypted under a DEK reads back exactly."""
        col = make_type()
        with patched_keys(dek=Fernet.generate_key()):
            stored = col.process_bind_param("hello world", None)
            assert stored is not None
            assert stored.startswith("air2:")
            read_back = col.process_result_value(stored, None)
            assert read_back == "hello world"

    def test_json_round_trip(self) -> None:
        """A JSON value encrypted under a DEK reads back."""
        col = make_type()
        original = [{"role": "user", "content": "[1,2,3]"}]
        with patched_keys(dek=Fernet.generate_key()):
            stored = col.process_bind_param(original, None)
            assert col.process_result_value(stored, None) == original

    def test_wrong_dek_cannot_read(self) -> None:
        """Ciphertext under one DEK cannot be read by another."""
        col = make_type()
        with patched_keys(dek=Fernet.generate_key()):
            stored = col.process_bind_param("mine", None)
        with patched_keys(
            dek=Fernet.generate_key(), keyring=None, edge=None
        ), pytest.raises(DataEncryptionError):
            col.process_result_value(stored, None)


class TestLegacyGlobalRead:
    """Global-key rows stay readable via the legacy path."""

    def test_global_key_row_reads_without_dek(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A global-key row decrypts with no DEK in context."""
        global_key = Fernet.generate_key()
        monkeypatch.setenv(
            "AIRUNNER_DATA_ENCRYPTION_KEYS",
            global_key.decode("utf-8"),
        )
        token = Fernet(global_key).encrypt(b"legacy value")
        stored = token.decode("utf-8")
        col = make_type()
        with patched_keys(dek=None, edge=None):
            read_back = col.process_result_value(stored, None)
            assert read_back == "legacy value"
