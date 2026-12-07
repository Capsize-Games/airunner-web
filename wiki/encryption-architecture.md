# Encryption Architecture

> **Last updated:** 2026-12-07

## Symmetric Encryption Primitives (`air2:`)

All new column, key-envelope, relay, and Local Node secret writes use
**HKDF-SHA256 + AES-256-GCM** (`air2:` wire format, implemented in
`server/src/airunner_engine/utils/crypto/aead.py`):

- Each encryption purpose derives an isolated 256-bit AES key from the
  underlying 256-bit DEK or server master key using HKDF-SHA256 with a
  purpose-specific `info` label (`PURPOSE_COLUMN`, `PURPOSE_DEK_WRAP`,
  `PURPOSE_FHE_WRAP`, `PURPOSE_RELAY`, `PURPOSE_ENTITY_INDEX`,
  `PURPOSE_SERVER_FIELD`) and a fresh per-message 16-byte HKDF salt plus
  12-byte GCM nonce.
- Column ciphertexts bind `<table>.<column>` as Associated Authenticated
  Data (AAD), preventing cross-column ciphertext swapping.
- **Fail-closed reads**: Ciphertext reads accept `air2:` and legacy
  Fernet (`gAAAAA`) tokens seamlessly during migration. Unencrypted
  plaintext in an encrypted column is rejected by default
  (`DataEncryptionError`) unless `AIRUNNER_ALLOW_LEGACY_PLAINTEXT_READ=1`
  is explicitly set during a migration window.
- **Per-user DEK wrapping**: Each user gets a random 256-bit DEK wrapped
  either by an Argon2id KEK (`time_cost=3, memory_cost=65536 KiB,
  parallelism=4`) or client-side under the A3 client-keys scheme
  (`/api/v1/auth/capsize/{unlock,client-keys/*}`, mounted on both hosted
  and Local Node).

## What we encrypt

Transparent column encryption covers opaque fields where no SQL `ILIKE`
or pgvector operator runs on the plaintext:

| Column(s) | Table | Mechanism |
|---|---|---|
| `summary` | `agent_memories` | Per-user DEK (`UserEncryptedText`, `air2:`) |
| `value`, `summary` | `conversations` | Per-user DEK (`UserEncryptedText`, `air2:`) |
| `content` | `conversation_turns` | Per-user DEK (`UserEncryptedText`, `air2:`) |
| `fact_text` | `knowledge_facts` | Per-user DEK (`UserEncryptedText`, `air2:`) |
| `episodic_summary`, `rolling_summary`, `key_topics` | `chat_sessions` | Per-user DEK (`UserEncryptedText`, `air2:`) |
| `entity`, `missing`, `question` | `curiosity_questions` | Per-user DEK (`UserEncryptedText`, `air2:`) |
| `reason` | `mood_history` | Per-user DEK (`UserEncryptedText`, `air2:`) |
| `private_thoughts` | `relationships` | Per-user DEK (`UserEncryptedText`, `air2:`) |
| `messages` | `bot_direct_message_threads` | Per-user DEK (`UserEncryptedText`, `air2:`) |
| `content`, `context_snapshot` | `posts` | Per-user DEK (`UserEncryptedText`, `air2:`) |
| `from_address`, `from_name`, `to`, `cc`, `subject` | `email_messages` | Per-user DEK (`UserEncryptedText`, `air2:`) |
| `display_name` | `email_contacts` | Per-user DEK (`UserEncryptedText`, `air2:`) |
| `display_name_ct`, `aliases_ct` | `entities` | Per-user DEK (`UserEncryptedText`, `air2:`) |
| `body` | `journal_entries` | Per-user DEK (`UserEncryptedText`, `air2:`) |
| `description` | `tasks`, `goals`, `calendar_events` | Per-user DEK (`UserEncryptedText`, `air2:`) |
| `api_key` | `llm_generator_settings` | Server AEAD (`data_encryption`, `air2:`) |
| `hf_api_key`, `civit_ai_api_key`, `openai_api_key` | `application_settings` | Server AEAD (`data_encryption`, `air2:`) |
| `auth` | `push_subscriptions` | Server/daemon AEAD (`EncryptedText`, `air2:`) |
| `incoming_text`, `reply_text` | `discord_gateway_message_logs` | Server/daemon AEAD (`EncryptedText`, `air2:`) |

Entity name lookup hashes (`entities.lookup_hash`) use a 128-bit
HMAC-SHA256 blind index keyed from the active user's DEK
(`PURPOSE_ENTITY_INDEX`).

---

## What we CANNOT encrypt with full-search capability

### The RAG / knowledge search columns

The knowledge pipeline stores text chunks in `document_chunks` with a `pgvector` embedding
alongside the raw text content:

```
document_chunks
  chunk_text    TEXT       ← plaintext needed for embedding + LLM context injection
  embedding     vector     ← float array, always plaintext (pgvector requirement)
```

And the knowledge-fact search path uses `ILIKE` pattern matching (planned migration to
pgvector once `ConversationTurn.content` is encrypted):

```
knowledge_facts
  body          TEXT       ← searched with ILIKE / vector similarity
  tags          TEXT[]     ← searched with ANY() operator
```

**Why ``document_chunks`` cannot be encrypted without sacrificing search:**

Similarity search (`<->`, `<=>`, cosine distance operators) operates on the raw float
vector. pgvector has no concept of encrypted vectors — the numbers must be plaintext at
query time. ``document_chunks`` is deliberately left plaintext for this reason.

For ``knowledge_facts``, ``conversation_turns``, and ``email_body_chunks``, however,
the ``embedding_enc`` column stores **post-quantum hybrid sealed embeddings**
using **ML-KEM-1024 (NIST FIPS 203) + HKDF-SHA256 + AES-256-GCM** (IND-CCA2,
see ``pq_embeddings.py``, ``fhe_helpers.py``, and ``fhe_search.py``).  Each
stored vector is sealed under the tenant's ML-KEM-1024 public key; the
corresponding secret key is wrapped with the user's DEK (`PURPOSE_FHE_WRAP`)
and cached in `fhe_cache` alongside the active DEK so search computes exact
`float64` dot products up to `PQ_EMBEDDING_CANDIDATE_CAP` (1000) candidates
without weakening confidentiality to IND-CPA-only CKKS.  Legacy TenSEAL CKKS
ciphertexts remain readable for backward compatibility during migration.

| Table | Column | Mechanism |
|---|---|---|
| ``knowledge_facts`` | ``embedding_enc`` | ML-KEM-1024 + AES-256-GCM (legacy CKKS read-compatible) |
| ``conversation_turns`` | ``embedding_enc`` | ML-KEM-1024 + AES-256-GCM (legacy CKKS read-compatible) |
| ``email_body_chunks`` | ``embedding_enc`` | ML-KEM-1024 + AES-256-GCM (legacy CKKS read-compatible) |
| ``document_chunks`` | ``embedding`` | Plaintext (pgvector requirement) |

Full-text / ILIKE search on `body` has the same constraint: the DB engine must see
plaintext to match patterns.

The only ways to search encrypted content are:
1. **Deterministic encryption** (same plaintext → same ciphertext) — allows equality
   checks but not similarity or ILIKE. Breaks semantic search entirely.
2. **Client-side search** — decrypt all records to the client, search in JS/WASM. Works
   only for small corpora; not viable for large knowledge bases.
3. **Trusted-enclave search** (e.g., AWS Nitro Enclaves) — requires infrastructure we
   do not have.

---

## The tradeoff we must communicate to users

| Feature | Fully encrypted? | Notes |
|---|---|---|
| Conversation messages | Yes | Per-user DEK (`air2:` AES-256-GCM) on `conversations.value` & `conversation_turns.content` |
| Agent memory & session summaries | Yes | Per-user DEK (`air2:`) on `agent_memories.summary` & `chat_sessions.*` |
| Journals, tasks, goals, calendar, posts, mood, curiosity | Yes | Per-user DEK (`air2:`) via `UserEncryptedText` |
| Knowledge facts text | Yes | Per-user DEK (`air2:`) on `knowledge_facts.fact_text` |
| Knowledge facts, turns & email embeddings | Yes | ML-KEM-1024 + AES-256-GCM sealed embeddings |
| Document chunk text | **No** | Needed for uploaded-document RAG recall |
| pgvector embeddings (`document_chunks`, `entities`) | **No** | pgvector requires plaintext float vectors |

Users who want the **highest possible privacy** must understand: enabling the knowledge /
RAG features means their conversation-derived facts and uploaded document text live in
plaintext in the database (inside their tenant schema, but not encrypted beyond OS-level
disk encryption).

### The user choice we should expose

Offer a **Knowledge & RAG** toggle in UwU Preferences:

```
[ ] Enable knowledge base & memory recall
    "Lets your UwU remember facts about you across conversations.
     Requires storing some content in a searchable (unencrypted) form.
     Turn this off for maximum privacy — your UwU will still remember
     things within a session."
```

When disabled:
- `knowledge_tools/recall.py` returns empty results immediately
- `knowledge_crud.py` skips the write path
- `document_chunks` table stays empty
- `knowledge_facts` table stays empty
- Conversation `value` + summaries are still encrypted (or can be)

When enabled:
- Full RAG pipeline runs as today
- Users are informed that fact/document text is searchable plaintext

This is a per-chatbot or per-account preference stored in `users.settings` JSONB.

---

## Phased rollout plan

### Phase 1 — Encrypt what we can (no RAG impact)
- Encrypt `conversations.value` with the existing Fernet key (server-held)
- Encrypt `episodic_summaries.summary`
- Add migration — encryption happens on next write, old rows get a lazy backfill job
- **Delivers**: all message content protected at rest against DB leaks

### Phase 2 — User-facing RAG toggle
- Add `rag_enabled` boolean to user settings (default: `true`)
- Wire `knowledge_crud.py` and `recall.py` to respect it
- Add the toggle to UwU Preferences UI
- **Delivers**: users who want maximum privacy can opt out

### Phase 3 — True E2E (future, complex)
- Key lives in client (derived from password or passphrase, never sent to server)
- Server stores only ciphertext for `conversations.value`
- RAG is unavailable when E2E is enabled (there is no other option)
- Requires: client-side PBKDF2/Argon2, encrypted payload wrapped per-turn,
  server is completely blind to message content
- **Blocker**: session resumption across devices requires key sync (iCloud Keychain /
  hardware security key); out of scope until user demand justifies complexity

---

## Current status

| Item | Done? |
|---|---|
| HKDF-SHA256 + AES-256-GCM (`air2:`) AEAD + AAD + fail-closed reads | Yes (legacy Fernet read-compatible) |
| Argon2id DEK envelope & A3 client-keys (hosted + Local Node) | Yes |
| `AgentMemory.summary`, `conversations.{value,summary}`, `ConversationTurn.content` | Yes (per-user DEK, `UserEncryptedText`) |
| `KnowledgeFact.fact_text` | Yes (per-user DEK, `UserEncryptedText`) |
| `ChatSession`, `CuriosityQuestion`, `MoodHistory`, `Relationship`, `BotDirectMessageThread`, `Post`, `EmailContact`, `JournalEntry`, `Task`, `Goal`, `CalendarEvent` | Yes (per-user DEK, `UserEncryptedText` + login backfill) |
| `EmailMessage.{from_address,from_name,to,cc,subject}` & `Entity.{display_name_ct,aliases_ct}` | Yes (per-user DEK, `UserEncryptedText`) |
| Per-DEK `Entity.lookup_hash` blind index | Yes (`PURPOSE_ENTITY_INDEX`) |
| `ConversationTurn`, `KnowledgeFact`, `EmailBodyChunk` `embedding_enc` | Yes (ML-KEM-1024 + AES-256-GCM; legacy CKKS read-compatible) |
| `llm_generator_settings.api_key` & `application_settings.{hf,civit_ai,openai}_api_key` | Yes (server AEAD, `air2:`) |
| `push_subscriptions.auth` & `discord_gateway_message_logs.{incoming_text,reply_text}` | Yes (server/daemon AEAD, `EncryptedText`) |
| Portable sync snapshot signing (`ML-DSA-87` v2 + legacy Ed25519 v1 read) | Yes |
| Local Node OS-keyring / AEAD API key & `AIRBKP1` encrypted backups | Yes |
| `Entity.embedding` (encrypted vector) | Not yet — still plaintext pgvector, scheduled for migration |
| RAG toggle UI | Not yet |
| User-facing privacy disclosure for RAG | Partial (disclosed in `/privacy`; per-setting UI toggle pending) |

### Production backfill & migration note

When rolling out newly encrypted columns (`chat_sessions`, `journal_entries`,
`tasks`, `goals`, `calendar_events`, `posts`, `mood_history`, `relationships`,
`curiosity_questions`, `bot_direct_message_threads`, `email_contacts`) to
existing hosted tenants that hold historical plaintext rows:

1. Deploy with `AIRUNNER_ALLOW_LEGACY_PLAINTEXT_READ=1` during the transition
   window so pre-existing plaintext rows remain readable until each user's
   next login runs `backfill_user_encryption` (which re-encrypts legacy
   Fernet and plaintext rows into `air2:` with column AAD).
2. Existing `embedding_enc` rows from before the PQ/FHE deployment catch up
   via `server/src/airunner_engine/embedding_backfill.py` on next login.
3. Once tenant backfill completes, unset
   `AIRUNNER_ALLOW_LEGACY_PLAINTEXT_READ` so fail-closed plaintext downgrade
   protection is active everywhere.
