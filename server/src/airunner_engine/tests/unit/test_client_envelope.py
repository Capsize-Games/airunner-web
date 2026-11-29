"""A3 client-envelope tests (CLIENT_KEYS_CONTRACT §§2-4, 7).

Proves: correct unlock/recovery secrets round-trip the DEK;
wrong or absent secrets cannot unwrap; an unlock-secret change
re-wraps without changing the DEK or ciphertext made under
it; migration from the login-password envelope preserves the
DEK and fails cleanly on a wrong password.
"""

from __future__ import annotations

import pytest
from cryptography.fernet import Fernet

from airunner_engine.utils.crypto.client_envelope import (
    create_client_envelope,
    migrate_password_envelope,
    recover_dek,
    rewrap_unlock_copy,
    setup_client_keys,
    unwrap_with_secret,
)
from airunner_engine.utils.crypto.user_envelope import (
    EnvelopeError,
    derive_kek,
    encode_salt,
    generate_dek,
    generate_kdf_salt,
    wrap_dek,
)

_CHEAP = {"time_cost": 1, "memory_cost": 8192, "parallelism": 1}
_UNLOCK = "unlock secret chosen by the user"
_RECOVERY = "recovery secret kept offline"
_PASSWORD = "login password (a different secret)"


def _password_envelope(dek: bytes) -> tuple[str, str, dict]:
    """Wrap *dek* the pre-A3 way: KEK from the login password."""
    salt = generate_kdf_salt()
    wrapped = wrap_dek(dek, derive_kek(_PASSWORD, salt, _CHEAP))
    return wrapped, encode_salt(salt), dict(_CHEAP)


class TestSetupAndUnlock:
    """Fresh setup wraps one DEK under both client secrets."""

    def test_unlock_secret_round_trips(self) -> None:
        """The unlock secret unwraps the freshly generated DEK."""
        dek, envelope = setup_client_keys(_UNLOCK, _RECOVERY, _CHEAP)
        assert unwrap_with_secret(envelope.unlock, _UNLOCK) == dek

    def test_recovery_secret_round_trips(self) -> None:
        """The recovery secret unwraps the same DEK."""
        dek, envelope = setup_client_keys(_UNLOCK, _RECOVERY, _CHEAP)
        assert unwrap_with_secret(envelope.recovery, _RECOVERY) == dek

    def test_copies_have_independent_salts(self) -> None:
        """Each copy stores its own salt and KDF parameters."""
        _dek, envelope = setup_client_keys(_UNLOCK, _RECOVERY, _CHEAP)
        assert envelope.unlock.kdf_salt != envelope.recovery.kdf_salt
        assert envelope.unlock.kdf_params == _CHEAP
        assert envelope.recovery.kdf_params == _CHEAP

    def test_content_ciphertext_survives_unlock(self) -> None:
        """Ciphertext under the DEK decrypts after unlocking."""
        dek, envelope = setup_client_keys(_UNLOCK, _RECOVERY, _CHEAP)
        token = Fernet(dek).encrypt(b"stored history")
        unlocked = unwrap_with_secret(envelope.unlock, _UNLOCK)
        assert Fernet(unlocked).decrypt(token) == b"stored history"


class TestFailClosed:
    """Wrong or absent client secrets unwrap nothing."""

    def test_wrong_unlock_secret_fails(self) -> None:
        """A wrong unlock secret raises instead of decrypting."""
        _dek, envelope = setup_client_keys(_UNLOCK, _RECOVERY, _CHEAP)
        with pytest.raises(EnvelopeError):
            unwrap_with_secret(envelope.unlock, "not the secret")

    def test_wrong_recovery_secret_fails(self) -> None:
        """A wrong recovery secret raises instead of decrypting."""
        _dek, envelope = setup_client_keys(_UNLOCK, _RECOVERY, _CHEAP)
        with pytest.raises(EnvelopeError):
            unwrap_with_secret(envelope.recovery, "not the secret")

    def test_login_password_is_not_an_unlock_secret(self) -> None:
        """The login credential derives a different KEK (§3)."""
        _dek, envelope = setup_client_keys(_UNLOCK, _RECOVERY, _CHEAP)
        with pytest.raises(EnvelopeError):
            unwrap_with_secret(envelope.unlock, _PASSWORD)

    def test_absent_secret_fails(self) -> None:
        """An empty secret is refused before any derivation."""
        _dek, envelope = setup_client_keys(_UNLOCK, _RECOVERY, _CHEAP)
        with pytest.raises(EnvelopeError):
            unwrap_with_secret(envelope.unlock, "")

    def test_setup_requires_both_secrets(self) -> None:
        """Setup with a missing recovery secret produces nothing."""
        with pytest.raises(EnvelopeError):
            setup_client_keys(_UNLOCK, "", _CHEAP)


class TestRewrapAndRecovery:
    """Secret changes re-wrap; the DEK and ciphertext persist."""

    def test_unlock_change_keeps_dek_and_ciphertext(self) -> None:
        """Re-wrapping under a new unlock secret keeps the DEK."""
        dek, envelope = setup_client_keys(_UNLOCK, _RECOVERY, _CHEAP)
        token = Fernet(dek).encrypt(b"history survives rewrap")
        new_copy = rewrap_unlock_copy(dek, "new unlock secret", _CHEAP)
        assert new_copy.kdf_salt != envelope.unlock.kdf_salt
        unlocked = unwrap_with_secret(new_copy, "new unlock secret")
        assert unlocked == dek
        assert Fernet(unlocked).decrypt(token) == (
            b"history survives rewrap"
        )
        with pytest.raises(EnvelopeError):
            unwrap_with_secret(new_copy, _UNLOCK)

    def test_recovery_sets_new_unlock_secret(self) -> None:
        """Recovery unwraps the DEK and issues a fresh unlock copy."""
        dek, envelope = setup_client_keys(_UNLOCK, _RECOVERY, _CHEAP)
        recovered, new_copy = recover_dek(
            envelope.recovery, _RECOVERY, "replacement unlock", _CHEAP
        )
        assert recovered == dek
        assert unwrap_with_secret(new_copy, "replacement unlock") == dek
        # The recovery copy itself stays valid (§4).
        assert unwrap_with_secret(envelope.recovery, _RECOVERY) == dek

    def test_wrong_recovery_secret_recovers_nothing(self) -> None:
        """A wrong recovery secret yields no DEK and no copy."""
        _dek, envelope = setup_client_keys(_UNLOCK, _RECOVERY, _CHEAP)
        with pytest.raises(EnvelopeError):
            recover_dek(envelope.recovery, "wrong", "new unlock", _CHEAP)


class TestMigration:
    """§7: the password wrap migrates without changing the DEK."""

    def test_migration_preserves_dek_and_ciphertext(self) -> None:
        """Migrated wraps open the same DEK as the password wrap."""
        dek = generate_dek()
        token = Fernet(dek).encrypt(b"pre-migration history")
        wrapped, salt, params = _password_envelope(dek)
        migrated, envelope = migrate_password_envelope(
            wrapped, salt, params, _PASSWORD,
            _UNLOCK, _RECOVERY, _CHEAP,
        )
        assert migrated == dek
        unlocked = unwrap_with_secret(envelope.unlock, _UNLOCK)
        assert Fernet(unlocked).decrypt(token) == (
            b"pre-migration history"
        )

    def test_wrong_password_migrates_nothing(self) -> None:
        """A wrong current password raises; no envelope results."""
        wrapped, salt, params = _password_envelope(generate_dek())
        with pytest.raises(EnvelopeError):
            migrate_password_envelope(
                wrapped, salt, params, "wrong password",
                _UNLOCK, _RECOVERY, _CHEAP,
            )

    def test_password_no_longer_unlocks_after_migration(self) -> None:
        """The new unlock copy is not openable by the password."""
        wrapped, salt, params = _password_envelope(generate_dek())
        _dek, envelope = migrate_password_envelope(
            wrapped, salt, params, _PASSWORD,
            _UNLOCK, _RECOVERY, _CHEAP,
        )
        with pytest.raises(EnvelopeError):
            unwrap_with_secret(envelope.unlock, _PASSWORD)

    def test_create_envelope_wraps_both_copies(self) -> None:
        """Both copies of one envelope open the same DEK."""
        dek = generate_dek()
        envelope = create_client_envelope(
            dek, _UNLOCK, _RECOVERY, _CHEAP
        )
        assert unwrap_with_secret(envelope.unlock, _UNLOCK) == dek
        assert unwrap_with_secret(envelope.recovery, _RECOVERY) == dek
