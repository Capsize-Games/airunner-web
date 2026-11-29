"""Recovery rejects restricted accounts before key use."""

from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from extensions.auth.server.recovery_key_crypto import create_recovery_envelope
from extensions.auth.server.recovery_service import _valid_recovery_dek


@pytest.mark.parametrize("field", ["is_suspended", "is_banned"])
def test_restricted_accounts_cannot_use_recovery_key(field: str) -> None:
    """Suspended and banned accounts receive the same generic failure."""
    key, wrapper = create_recovery_envelope(b"synthetic-encryption-key")
    account = SimpleNamespace(
        is_active=True, deleted=False, is_suspended=False, is_banned=False,
        recovery_wrapped_dek=wrapper,
    )
    setattr(account, field, True)
    with pytest.raises(HTTPException) as error:
        _valid_recovery_dek(account, key)
    assert error.value.status_code == 400
    assert error.value.detail == "Invalid recovery details"
