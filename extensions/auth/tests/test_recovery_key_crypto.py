"""Unit tests for the recovery-key DEK envelope format."""

import pytest
from airunner_engine.utils.crypto.user_envelope import (
    EnvelopeError,
    generate_dek,
)

from extensions.auth.server.recovery_key_crypto import (
    create_recovery_envelope,
    unwrap_dek_for_recovery,
)


def test_recovery_envelope_roundtrips_the_existing_dek() -> None:
    """A recovery wrapper decrypts to the same random DEK."""
    dek = generate_dek()
    key, wrapped = create_recovery_envelope(dek)
    assert len(key.removeprefix("uwu-rk1.")) == 43
    assert unwrap_dek_for_recovery(wrapped, key) == dek


def test_modified_recovery_key_cannot_unwrap_dek() -> None:
    """A changed secret is rejected by the authenticated envelope."""
    key, wrapped = create_recovery_envelope(generate_dek())
    altered = key[:-1] + ("A" if key[-1] != "A" else "B")
    with pytest.raises(EnvelopeError):
        unwrap_dek_for_recovery(wrapped, altered)
