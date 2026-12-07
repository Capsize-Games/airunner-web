"""Signed portable snapshot envelope schema (ML-DSA-87 v2 + Ed25519 v1)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from projects.uwuchat.server.portable.bundle_schema import PortableBundle
from projects.uwuchat.server.portable.signing_keys import ALG_ED25519


class SignedSnapshot(BaseModel):
    """A full snapshot signed by one instance-held signing key."""

    model_config = ConfigDict(extra="forbid")
    schema_version: int = Field(ge=1, le=2)
    algorithm: Literal["ml-dsa-87", "ed25519"] = ALG_ED25519
    key_id: str = Field(pattern="^[0-9a-f]{64}$")
    content_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    bundle: PortableBundle
    signature: str = Field(min_length=80, max_length=7000)


__all__ = ["SignedSnapshot"]
