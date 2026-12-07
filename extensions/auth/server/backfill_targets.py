"""Column target tables for user-encryption backfill.

Identifiers are hardcoded module constants — never request-derived.
"""

from __future__ import annotations

from airunner_engine.utils.crypto.aead import (
    PURPOSE_COLUMN_AEAD,
    aead_encrypt,
)

# Legacy Fernet → air2 targets: (table, column, aad_context).
FERNET_BACKFILL_TARGETS: tuple[tuple[str, str, str], ...] = (
    ("agent_memories", "summary", ""),
    ("conversation_turns", "content", ""),
    ("knowledge_facts", "fact_text", ""),
    ("conversations", "summary", ""),
    ("conversations", "value", ""),
    ("summaries", "content", ""),
    ("entities", "display_name_ct", ""),
    ("entities", "aliases_ct", ""),
    ("email_accounts", "credential_ciphertext", ""),
    ("email_messages", "subject", ""),
    ("email_messages", "body_snippet", ""),
    ("email_body_chunks", "content", ""),
    ("discord_gateway_configs", "token_ciphertext", ""),
)

# Newly protected tenant columns: (table, column, aad_context, is_json).
PLAINTEXT_BACKFILL_TARGETS: tuple[tuple[str, str, str, bool], ...] = (
    (
        "chat_sessions",
        "episodic_summary",
        "chat_sessions.episodic_summary",
        False,
    ),
    (
        "chat_sessions",
        "rolling_summary",
        "chat_sessions.rolling_summary",
        False,
    ),
    ("chat_sessions", "key_topics", "chat_sessions.key_topics", True),
    ("curiosity_questions", "entity", "curiosity_questions.entity", False),
    ("curiosity_questions", "missing", "curiosity_questions.missing", False),
    (
        "curiosity_questions",
        "question",
        "curiosity_questions.question",
        False,
    ),
    ("mood_history", "reason", "mood_history.reason", False),
    (
        "relationships",
        "private_thoughts",
        "relationships.private_thoughts",
        False,
    ),
    ("posts", "content", "posts.content", False),
    ("posts", "context_snapshot", "posts.context_snapshot", True),
    ("email_contacts", "display_name", "email_contacts.display_name", False),
    ("journal_entries", "body", "journal_entries.body", False),
    ("tasks", "description", "tasks.description", False),
    ("goals", "description", "goals.description", False),
    ("calendar_events", "description", "calendar_events.description", False),
)

def table_has_column(ts, table_name: str, column_name: str) -> bool:
    """Return True when *table_name* and *column_name* exist in *ts*."""
    import sqlalchemy as sa

    inspector = sa.inspect(ts.get_bind())
    if not inspector.has_table(table_name):
        return False
    return any(
        col["name"] == column_name
        for col in inspector.get_columns(table_name)
    )


def backfill_plaintext_column(
    ts,
    table_name: str,
    column_name: str,
    aad_context: str,
    is_json: bool,
    dek: bytes,
) -> int:
    """Encrypt legacy plaintext rows in newly protected tenant columns."""
    from airunner_engine.utils.crypto.user_encrypted_codec import _JSON_MARKER
    from sqlalchemy import text

    if not table_has_column(ts, table_name, column_name):
        return 0
    rows = ts.execute(
        text(
            f"SELECT id, {column_name} FROM {table_name} "  # nosec B608
            f"WHERE {column_name} IS NOT NULL AND {column_name} != '' "
            f"AND {column_name} NOT LIKE 'air2:%' "
            f"AND {column_name} NOT LIKE 'gAAAAA%'"
        )
    ).fetchall()
    if not rows:
        return 0
    update_sql = text(
        f"UPDATE {table_name} SET {column_name} = :val "  # nosec B608
        f"WHERE id = :rid"
    )
    aad = aad_context.encode("utf-8")
    count = 0
    for row_id, raw_val in rows:
        if not isinstance(raw_val, str) or not raw_val:
            continue
        payload = (
            f"{_JSON_MARKER}{raw_val}"
            if is_json and not raw_val.startswith(_JSON_MARKER)
            else raw_val
        )
        ct = aead_encrypt(
            payload.encode("utf-8"), dek, PURPOSE_COLUMN_AEAD, aad=aad
        ).decode("ascii")
        ts.execute(update_sql, {"val": ct, "rid": row_id})
        count += 1
        if count % 100 == 0:
            ts.flush()
    ts.flush()
    return count


__all__ = [
    "FERNET_BACKFILL_TARGETS",
    "PLAINTEXT_BACKFILL_TARGETS",
    "backfill_plaintext_column",
    "table_has_column",
]
