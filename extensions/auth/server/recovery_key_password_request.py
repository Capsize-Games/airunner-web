"""Password-confirmation body for recovery-key management routes."""

from pydantic import BaseModel, SecretStr


class RecoveryKeyPasswordRequest(BaseModel):
    """Current password required for owner-initiated key operations."""

    current_password: SecretStr


__all__ = ["RecoveryKeyPasswordRequest"]
