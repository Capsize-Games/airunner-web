"""Unit tests for UserEncryptedText round-trip correctness.

Covers the asymmetric read/write fallback bug where
process_result_value returned raw marker-prefixed plaintext
instead of calling _deserialize() on it. Fallback-write, edge,
and legacy-read tests live in
test_user_encrypted_type_fallback.py.
"""

from __future__ import annotations

import pytest
from user_encrypted_helpers import (
    make_type,
    patched_keys,
    serialized_list,
)

from airunner_engine.utils.crypto.data_encryption import (
    DataEncryptionError,
)
from airunner_engine.utils.crypto.user_encrypted_type import (
    _deserialize,
)


class TestProcessResultValueRoundTrip:
    """Verify process_result_value correctly round-trips values."""

    def test_no_key_list_raises(self) -> None:
        """A list written with no keys raises (fail-closed)."""
        original = [{"role": "assistant", "content": "Hello!"}]
        col = make_type()
        with patched_keys(
            dek=None, keyring=None, edge=None
        ), pytest.raises(
            DataEncryptionError, match="no per-user DEK"
        ):
            col.process_bind_param(original, None)

    def test_no_key_dict_raises(self) -> None:
        """A dict written with no keys raises (fail-closed)."""
        original = {"status": "ok", "count": 5}
        col = make_type()
        with patched_keys(
            dek=None, keyring=None, edge=None
        ), pytest.raises(
            DataEncryptionError, match="no per-user DEK"
        ):
            col.process_bind_param(original, None)

    def test_plain_string_raises_no_keys(self) -> None:
        """A plain string with no keys raises (fail-closed)."""
        original = "hello world"
        col = make_type()
        with patched_keys(
            dek=None, keyring=None, edge=None
        ), pytest.raises(
            DataEncryptionError, match="no per-user DEK"
        ):
            col.process_bind_param(original, None)

    def test_unencrypted_value_fails_closed_by_default(self) -> None:
        """Unencrypted values are refused by default (downgrade defense)."""
        original = [{"role": "assistant", "content": "Hi"}]
        marker_text = serialized_list(original)
        col = make_type()
        with patched_keys(
            dek=b"not-a-valid-dek-value", keyring=None
        ), pytest.raises(
            DataEncryptionError, match="refusing plaintext downgrade"
        ):
            col.process_result_value(marker_text, None)

    def test_legacy_plaintext_opt_in_deserializes_marker(
        self, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Marker plaintext reads only when legacy opt-in flag is set."""
        monkeypatch.setenv("AIRUNNER_ALLOW_LEGACY_PLAINTEXT_READ", "1")
        original = [{"role": "assistant", "content": "Hi"}]
        marker_text = serialized_list(original)
        col = make_type()
        with patched_keys(
            dek=b"not-a-valid-dek-value", keyring=None
        ):
            read_back = col.process_result_value(marker_text, None)
        assert read_back == original


class TestDeserializeSafety:
    """Confirm _deserialize is safe on any plaintext value."""

    def test_marker_prefixed_json_returns_parsed(self) -> None:
        """Marker-prefixed JSON is parsed to the original."""
        original = [{"key": "value"}]
        marker_text = serialized_list(original)
        assert _deserialize(marker_text) == original

    def test_plain_string_passes_through(self) -> None:
        """A plain string without the marker is returned as-is."""
        assert _deserialize("just a string") == "just a string"

    def test_json_looking_string_passes_through(self) -> None:
        """JSON-looking text without the marker is not parsed."""
        json_str = '{"key": "value"}'
        assert _deserialize(json_str) == json_str, (
            "Without the _JSON_MARKER prefix, strings that "
            "look like JSON must NOT be parsed"
        )
