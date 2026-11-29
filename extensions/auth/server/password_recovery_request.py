"""Body schema for password recovery using an account recovery key."""

from pydantic import BaseModel, SecretStr


class PasswordRecoveryRequest(BaseModel):
    """Email and one-time credentials for restoring account access."""

    email: str
    recovery_key: SecretStr
    new_password: SecretStr


__all__ = ["PasswordRecoveryRequest"]
