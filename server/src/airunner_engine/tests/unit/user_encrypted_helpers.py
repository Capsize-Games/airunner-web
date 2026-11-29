"""Shared helpers for the UserEncryptedText unit tests."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from unittest.mock import patch

from airunner_engine.utils.crypto.data_encryption import Keyring
from airunner_engine.utils.crypto.user_encrypted_type import (
    UserEncryptedText,
    _serialize,
)

TYPE_MODULE = "airunner_engine.utils.crypto.user_encrypted_type"

_SKIP = object()


def make_type() -> UserEncryptedText:
    """Return a fresh UserEncryptedText instance."""
    return UserEncryptedText()


def make_keyring(key: bytes) -> Keyring:
    """Build a one-key Keyring around *key*."""
    return Keyring(encrypt_key=key, decrypt_keys=(key,))


def serialized_list(value: list) -> str:
    """Return the plaintext marker+JSON string for *value*."""
    return _serialize(value).decode("utf-8")


@contextmanager
def patched_keys(
    dek: object = _SKIP,
    keyring: object = _SKIP,
    edge: object = _SKIP,
) -> Iterator[None]:
    """Patch the key getters on the type module."""
    getters = [
        ("get_user_dek", dek), ("get_keyring", keyring),
        ("get_edge_keyring", edge),
    ]
    with ExitStack() as stack:
        for name, value in getters:
            if value is not _SKIP:
                target = f"{TYPE_MODULE}.{name}"
                stack.enter_context(patch(target, return_value=value))
        yield
