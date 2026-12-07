"""Canonical signing and verification for complete portable snapshots.

Schema v2 uses NIST FIPS 204 ML-DSA-87 with domain-separated algorithm
binding.  Schema v1 (Ed25519) remains verifiable for legacy pinned peers
while cross-algorithm downgrade attempts are rejected.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.mldsa import MLDSA87PublicKey

from projects.uwuchat.server.portable.bundle_schema import PortableBundle
from projects.uwuchat.server.portable.signed_schema import SignedSnapshot
from projects.uwuchat.server.portable.signing_keys import (
    ALG_ED25519,
    ALG_MLDSA87,
    SigningPrivateKey,
    algorithm_for_key,
    algorithm_for_public_bytes,
    key_id as fingerprint,
    public_key_bytes,
)

_DOMAIN_V1 = b"uwuchat-portable-snapshot-v1\x00"
_DOMAIN_V2 = b"uwuchat-portable-snapshot-v2\x00"


def canonical_bundle(bundle: PortableBundle) -> bytes:
    """Serialize every schema-approved bundle field deterministically."""
    payload = bundle.model_dump(mode="json", exclude_none=False)
    return json.dumps(
        payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")
    ).encode("utf-8")


def _message_v1(key: str, digest: str) -> bytes:
    """Create the legacy v1 (Ed25519) domain-separated signature message."""
    return _DOMAIN_V1 + key.encode("ascii") + b"\x00" + digest.encode("ascii")


def _message_v2(algorithm: str, key: str, digest: str) -> bytes:
    """Create the v2 domain-separated message binding algorithm and key."""
    return (
        _DOMAIN_V2
        + algorithm.encode("ascii")
        + b"\x00"
        + key.encode("ascii")
        + b"\x00"
        + digest.encode("ascii")
    )


def sign_snapshot(
    bundle: PortableBundle, private_key: SigningPrivateKey
) -> SignedSnapshot:
    """Sign the full snapshot content with ML-DSA-87 (v2) or Ed25519 (v1)."""
    alg = algorithm_for_key(private_key)
    public = public_key_bytes(private_key)
    digest = hashlib.sha256(canonical_bundle(bundle)).hexdigest()
    identifier = fingerprint(public)
    if alg == ALG_MLDSA87:
        schema_version = 2
        msg = _message_v2(alg, identifier, digest)
    else:
        schema_version = 1
        msg = _message_v1(identifier, digest)
    signature = private_key.sign(msg)
    return SignedSnapshot(
        schema_version=schema_version,
        algorithm=alg,
        key_id=identifier,
        content_sha256=digest,
        bundle=bundle,
        signature=base64.b64encode(signature).decode("ascii"),
    )


def _verify_raw(
    envelope: SignedSnapshot,
    trusted_public_key: bytes,
    signature: bytes,
    digest: str,
) -> bool:
    """Verify the cryptographic signature according to version + algorithm."""
    if envelope.schema_version == 2 and envelope.algorithm == ALG_MLDSA87:
        pub = MLDSA87PublicKey.from_public_bytes(trusted_public_key)
        pub.verify(
            signature, _message_v2(envelope.algorithm, envelope.key_id, digest)
        )
        return True
    if envelope.schema_version == 1 and envelope.algorithm == ALG_ED25519:
        pub = Ed25519PublicKey.from_public_bytes(trusted_public_key)
        pub.verify(signature, _message_v1(envelope.key_id, digest))
        return True
    return False


def verify_snapshot(
    envelope: SignedSnapshot, trusted_public_key: bytes
) -> bool:
    """Verify key pin, algorithm match, bundle digest, and signature."""
    key_alg = algorithm_for_public_bytes(trusted_public_key)
    if key_alg is None or key_alg != envelope.algorithm:
        return False
    if not hmac.compare_digest(
        fingerprint(trusted_public_key), envelope.key_id
    ):
        return False
    digest = hashlib.sha256(canonical_bundle(envelope.bundle)).hexdigest()
    if not hmac.compare_digest(digest, envelope.content_sha256):
        return False
    try:
        signature = base64.b64decode(envelope.signature, validate=True)
        return _verify_raw(envelope, trusted_public_key, signature, digest)
    except (ValueError, InvalidSignature):
        return False


__all__ = ["canonical_bundle", "sign_snapshot", "verify_snapshot"]
