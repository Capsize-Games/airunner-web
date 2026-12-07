"""Local Node gate tests for UserEncryptedText (A3 §1.3, §5).

Behind the gate, a write with no per-user DEK fails closed —
the edge key and the global keyring are not fallbacks for
account data. With the gate off (hosted/desktop posture) the
historical behavior is unchanged. Legacy rows stay readable
via the logged legacy path until re-written (§7.5), and a
rewrite under an unlocked DEK re-encrypts them.
"""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from user_encrypted_helpers import (
    make_keyring,
    make_type,
    patched_keys,
)

from airunner_engine.utils.crypto.data_encryption import (
    DataEncryptionError,
)


@pytest.fixture()
def _local_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    """Engage the offline master gate (Local Node posture)."""
    monkeypatch.setenv("AIRUNNER_OFFLINE_MODE", "1")


@pytest.fixture()
def _hosted(monkeypatch: pytest.MonkeyPatch) -> None:
    """Force the gate off regardless of the ambient environment."""
    monkeypatch.setenv("AIRUNNER_OFFLINE_MODE", "0")


class TestLockedWritesFailClosed:
    """No client key (no DEK) means no write on the Local Node."""

    @pytest.mark.usefixtures("_local_gate")
    def test_edge_key_is_not_a_fallback(self) -> None:
        """An available edge key must not accept a locked write."""
        col = make_type()
        with patched_keys(
            dek=None,
            keyring=None,
            edge=make_keyring(Fernet.generate_key()),
        ), pytest.raises(
            DataEncryptionError, match="local node is locked"
        ):
            col.process_bind_param("account secret", None)

    @pytest.mark.usefixtures("_local_gate")
    def test_global_keyring_is_not_a_fallback(self) -> None:
        """A configured global keyring must not accept the write."""
        col = make_type()
        with patched_keys(
            dek=None,
            keyring=make_keyring(Fernet.generate_key()),
            edge=make_keyring(Fernet.generate_key()),
        ), pytest.raises(
            DataEncryptionError, match="local node is locked"
        ):
            col.process_bind_param({"k": "v"}, None)

    @pytest.mark.usefixtures("_local_gate")
    def test_unlocked_write_round_trips(self) -> None:
        """With the client DEK present, write/read round-trips."""
        col = make_type()
        with patched_keys(dek=Fernet.generate_key()):
            stored = col.process_bind_param("local history", None)
            assert stored is not None
            assert col.process_result_value(stored, None) == (
                "local history"
            )

    @pytest.mark.usefixtures("_local_gate")
    def test_locked_read_of_dek_row_raises(self) -> None:
        """A DEK row cannot be read while the node is locked."""
        col = make_type()
        with patched_keys(dek=Fernet.generate_key()):
            stored = col.process_bind_param("mine", None)
        with patched_keys(
            dek=None, keyring=None, edge=None
        ), pytest.raises(DataEncryptionError):
            col.process_result_value(stored, None)


class TestLegacyRowsBehindGate:
    """Pre-A3 rows migrate by logged read + re-encryption (§7.5)."""

    @pytest.mark.usefixtures("_local_gate")
    def test_legacy_edge_row_reads_then_reencrypts(self) -> None:
        """A legacy Fernet edge row reads and re-writes under v2 DEK."""
        from airunner_engine.utils.crypto.user_encrypted_codec import (
            decrypt_with_key,
        )

        edge_key = Fernet.generate_key()
        stored = Fernet(edge_key).encrypt(b"legacy local row")
        col = make_type()
        dek = Fernet.generate_key()
        with patched_keys(
            dek=dek, keyring=None, edge=make_keyring(edge_key)
        ):
            value = col.process_result_value(
                stored.decode("utf-8"), None
            )
            assert value == "legacy local row"
            rewritten = col.process_bind_param(value, None)
        assert rewritten is not None
        assert rewritten.startswith("air2:")
        assert decrypt_with_key(
            rewritten.encode("utf-8"), dek
        ) == b"legacy local row"


class TestHostedParity:
    """Gate off: the historical fallback behavior is unchanged."""

    @pytest.mark.usefixtures("_hosted")
    def test_edge_write_still_available_off_gate(self) -> None:
        """Desktop/single-tenant edge writes use v2 AES-256-GCM."""
        from airunner_engine.utils.crypto.user_encrypted_codec import (
            decrypt_with_key,
        )

        edge_key = Fernet.generate_key()
        col = make_type()
        with patched_keys(
            dek=None, keyring=None, edge=make_keyring(edge_key)
        ):
            stored = col.process_bind_param("desktop secret", None)
        assert stored is not None
        assert stored.startswith("air2:")
        plain = decrypt_with_key(stored.encode("utf-8"), edge_key)
        assert plain == b"desktop secret"
