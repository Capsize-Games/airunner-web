"""Authenticated passphrase encryption for Local Node backup archives.

Wire format (``AIRBKP1\\x00``):
- 8-byte magic header ``b"AIRBKP1\\x00"``
- 2-byte big-endian JSON header length
- UTF-8 JSON header ``{"salt": "<b64>", "kdf": {...}}``
- 12-byte AES-256-GCM nonce
- AES-256-GCM ciphertext of the tar archive bytes (entire prefix as AAD)

Key derivation uses Argon2id (``DEFAULT_KDF_PARAMS``) + HKDF-SHA256.
"""

from __future__ import annotations

import json
import os
import struct
from pathlib import Path

from airunner_engine.utils.crypto.aead import derive_subkey_from_bytes
from airunner_engine.utils.crypto.user_envelope import (
    DEFAULT_KDF_PARAMS,
    decode_salt,
    derive_kek,
    encode_salt,
    generate_kdf_salt,
)
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from projects.uwuchat.local_node.operator_errors import (
    LocalNodeOperatorError,
)

BACKUP_ENC_MAGIC = b"AIRBKP1\x00"
_BACKUP_PURPOSE = b"airunner:local-backup:v1"
_NONCE_LEN = 12
_TAG_LEN = 16


def is_encrypted_backup(path: Path) -> bool:
    """Return True when *path* begins with the encrypted backup magic."""
    try:
        with path.open("rb") as stream:
            return stream.read(len(BACKUP_ENC_MAGIC)) == BACKUP_ENC_MAGIC
    except OSError:
        return False


def encrypt_backup_bytes(tar_bytes: bytes, passphrase: str) -> bytes:
    """Encrypt *tar_bytes* under *passphrase* with Argon2id + AES-256-GCM."""
    if not passphrase:
        raise LocalNodeOperatorError("backup passphrase must not be empty")
    salt = generate_kdf_salt()
    kdf_params = dict(DEFAULT_KDF_PARAMS)
    kek = derive_kek(passphrase, salt, params=kdf_params)
    enc_key = derive_subkey_from_bytes(kek, _BACKUP_PURPOSE)
    header_json = json.dumps(
        {"salt": encode_salt(salt), "kdf": kdf_params},
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    prefix = (
        BACKUP_ENC_MAGIC + struct.pack(">H", len(header_json)) + header_json
    )
    nonce = os.urandom(_NONCE_LEN)
    ciphertext = AESGCM(enc_key).encrypt(nonce, tar_bytes, prefix)
    return prefix + nonce + ciphertext


def decrypt_backup_bytes(raw: bytes, passphrase: str) -> bytes:
    """Decrypt and authenticate an ``AIRBKP1`` encrypted backup archive."""
    min_prefix = len(BACKUP_ENC_MAGIC) + 2
    if not raw.startswith(BACKUP_ENC_MAGIC) or len(raw) < min_prefix:
        raise LocalNodeOperatorError("corrupt encrypted backup header")
    (header_len,) = struct.unpack(
        ">H", raw[len(BACKUP_ENC_MAGIC):min_prefix]
    )
    header_end = min_prefix + header_len
    if len(raw) < header_end + _NONCE_LEN + _TAG_LEN:
        raise LocalNodeOperatorError("truncated encrypted backup archive")
    prefix = raw[:header_end]
    try:
        meta = json.loads(raw[min_prefix:header_end].decode("utf-8"))
        salt = decode_salt(meta["salt"])
        kek = derive_kek(passphrase, salt, params=meta.get("kdf"))
        enc_key = derive_subkey_from_bytes(kek, _BACKUP_PURPOSE)
        nonce = raw[header_end:header_end + _NONCE_LEN]
        ciphertext = raw[header_end + _NONCE_LEN:]
        return AESGCM(enc_key).decrypt(nonce, ciphertext, prefix)
    except (KeyError, ValueError, TypeError, InvalidTag) as exc:
        raise LocalNodeOperatorError(
            "failed to decrypt backup archive — wrong passphrase or "
            "corrupted file"
        ) from exc


__all__ = [
    "BACKUP_ENC_MAGIC",
    "decrypt_backup_bytes",
    "encrypt_backup_bytes",
    "is_encrypted_backup",
]
