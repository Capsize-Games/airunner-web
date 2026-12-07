"""Account key-cache eviction and background encryption backfill helpers.

Centralises DEK/FHE/relay cache eviction (on logout, password reset,
account deletion, and refresh-token replay) and upgrades legacy Fernet
and plaintext tenant rows to ``air2:`` HKDF-SHA256 + AES-256-GCM.
"""

from __future__ import annotations

import logging
import os

from airunner_engine.conf.env_flags import is_offline_mode
from airunner_engine.utils.crypto.aead import (
    PURPOSE_COLUMN_AEAD,
    aead_encrypt,
)
from airunner_engine.utils.crypto.data_encryption import get_keyring
from airunner_engine.utils.crypto.dek_cache import cache_evict, cache_set
from airunner_engine.utils.crypto.fhe_cache import fhe_cache_evict

from extensions.auth.server.backfill_targets import (
    FERNET_BACKFILL_TARGETS,
    PLAINTEXT_BACKFILL_TARGETS,
    backfill_plaintext_column,
    table_has_column,
)

logger = logging.getLogger("airunner.auth.backfill")


def evict_account_key_caches(account_id: int) -> None:
    """Evict DEK, FHE/PQ context, and Redis relay entries for *account_id*."""
    try:
        cache_evict(account_id)
    except Exception:
        logger.debug("DEK cache evict failed for %d", account_id)
    try:
        fhe_cache_evict(account_id)
    except Exception:
        logger.debug("FHE cache evict failed for %d", account_id)
    redis_url = os.environ.get("AIRUNNER_REDIS_URL", "").strip()
    if is_offline_mode() or not redis_url:
        return
    try:
        from airunner_engine.tasks.redis_client import dek_relay_delete

        dek_relay_delete(account_id)
    except Exception:
        logger.debug("DEK relay delete failed for %d", account_id)


def _resolve_backfill_account(
    account_id: int, dek_or_password: bytes | str
) -> tuple[str, bytes] | None:
    """Return ``(tenant_schema, dek)`` for backfill, or None to skip."""
    from extensions.auth.server.models import Account
    from extensions.auth.server.storage import public_session

    with public_session() as pub_session:
        account = (
            pub_session.query(Account)
            .filter(Account.id == account_id)
            .first()
        )
        if account is None:
            return None
        tenant_schema = account.tenant_schema
        wrapped = account.wrapped_dek
        salt_b64 = account.dek_kdf_salt
        params = account.dek_kdf_params

    if isinstance(dek_or_password, (bytes, bytearray)):
        return tenant_schema, bytes(dek_or_password)
    if wrapped is None or not salt_b64:
        return None
    from airunner_engine.utils.crypto.user_envelope import (
        decode_salt,
        derive_kek,
        unwrap_dek,
    )

    kek = derive_kek(dek_or_password, decode_salt(salt_b64), params=params)
    return tenant_schema, unwrap_dek(wrapped, kek)


def _decrypt_legacy_fernet(raw: bytes, fernets: list) -> bytes | None:
    """Try decrypting a legacy Fernet token across candidate keys."""
    from cryptography.fernet import InvalidToken

    for fernet in fernets:
        try:
            return fernet.decrypt(raw)
        except (InvalidToken, ValueError):
            logger.debug("Legacy Fernet key candidate did not match")
    return None


def _upgrade_rows(
    ts,
    table_name: str,
    column_name: str,
    rows: list,
    fernets: list,
    dek: bytes,
    aad: bytes,
) -> int:
    """Re-encrypt legacy Fernet rows into ``air2:`` and return count."""
    from sqlalchemy import text

    update_sql = text(
        f"UPDATE {table_name} SET {column_name} = :val "  # nosec B608
        f"WHERE id = :rid"
    )
    re_encrypted = 0
    for row_id, ciphertext in rows:
        if not isinstance(ciphertext, str):
            continue
        plaintext = _decrypt_legacy_fernet(ciphertext.encode("utf-8"), fernets)
        if plaintext is None:
            continue
        upgraded = aead_encrypt(
            plaintext, dek, PURPOSE_COLUMN_AEAD, aad=aad
        ).decode("ascii")
        ts.execute(update_sql, {"val": upgraded, "rid": row_id})
        re_encrypted += 1
        if re_encrypted % 100 == 0:
            ts.flush()
    ts.flush()
    return re_encrypted


def _backfill_column(
    ts,
    account_id: int,
    table_name: str,
    column_name: str,
    aad_context: str,
    fernets: list,
    dek: bytes,
) -> int:
    """Upgrade ``gAAAAA...`` rows in one column to ``air2:`` AES-256-GCM."""
    from sqlalchemy import text

    if not table_has_column(ts, table_name, column_name):
        return 0
    rows = ts.execute(
        text(
            f"SELECT id, {column_name} FROM {table_name} "  # nosec B608
            f"WHERE {column_name} LIKE 'gAAAAA%'"
        )
    ).fetchall()
    if not rows:
        return 0
    count = _upgrade_rows(
        ts, table_name, column_name, rows, fernets, dek,
        aad_context.encode("utf-8"),
    )
    if count:
        logger.info(
            "Backfill %s.%s: %d rows upgraded for account %d",
            table_name, column_name, count, account_id,
        )
    return count


def backfill_user_encryption(
    account_id: int, dek_or_password: bytes | str
) -> None:
    """Upgrade legacy Fernet and plaintext rows to ``air2:`` under DEK."""
    from cryptography.fernet import Fernet

    try:
        resolved = _resolve_backfill_account(account_id, dek_or_password)
        if resolved is None:
            return
        tenant_schema, dek = resolved
        cache_set(account_id, dek)

        fernets = [Fernet(dek)]
        keyring = get_keyring(required=False)
        if keyring is not None:
            fernets.extend(Fernet(k) for k in keyring.decrypt_keys)

        from extensions.auth.server.storage import (
            key_for_schema as tenant_key_from_schema,
        )
        from extensions.auth.server.storage import (
            reset_tenant,
            set_tenant,
            tenant_session,
        )

        tenant_token = set_tenant(tenant_key_from_schema(tenant_schema))
        try:
            with tenant_session() as ts:
                for table, column, aad in FERNET_BACKFILL_TARGETS:
                    _backfill_column(
                        ts, account_id, table, column, aad, fernets, dek
                    )
                for table, col, aad, is_json in PLAINTEXT_BACKFILL_TARGETS:
                    backfill_plaintext_column(
                        ts, table, col, aad, is_json, dek
                    )
        finally:
            reset_tenant(tenant_token)
    except Exception:
        logger.exception("Backfill failed for account %d", account_id)


__all__ = ["backfill_user_encryption", "evict_account_key_caches"]
