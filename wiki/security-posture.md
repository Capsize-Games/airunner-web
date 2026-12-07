# Security Posture

> **Last updated:** 2026-12-07
> This document records the current security controls, compliance mode,
> and rate-limit/guard configuration for audit reference.

---

## 1. PCI Compliance

### Stripe Integration Mode

**SAQ A** — the lightest PCI-DSS compliance tier.

- Only **Stripe Checkout Sessions** are used (see
  [`extensions/auth/server/stripe_routes.py`](../extensions/auth/server/stripe_routes.py)).
  The `/checkout` endpoint creates a Stripe Checkout Session and returns
  the redirect URL to the client; the customer enters card details on
  Stripe's hosted page.
- Raw card data **never** touches our servers, logs, or database.
- The `/webhook` endpoint receives event notifications from Stripe,
  verified via `stripe.Webhook.construct_event` with the
  `STRIPE_WEBHOOK_SECRET`.
- All subscription management (upgrade, downgrade, cancel) happens
  through Stripe Customer Portal (`/portal` endpoint).

### What SAQ A requires (and what we have)

| Requirement | Status |
|---|---|
| Card data never transits our infra | ✅ Stripe Checkout only |
| Written security policy | ✅ This document |
| Vuln-scan cadence | TBD — see [Vulnerability Scanning](#4-vulnerability-scanning) |
| Access control | ✅ JWT + tenant isolation |

---

## 2. Encryption at Rest

### Database-Level

- **Column-level authenticated encryption** via **HKDF-SHA256 + AES-256-GCM**
  (`air2:` wire format with per-column AAD `<table>.<column>` and
  fail-closed plaintext downgrade protection; legacy Fernet `gAAAAA` reads
  remain supported during backfill — see
  [`wiki/encryption-architecture.md`](encryption-architecture.md)):
  - **Per-user DEK (`UserEncryptedText`)**: `Conversation.value`,
    `Conversation.summary`, `ConversationTurn.content`,
    `AgentMemory.summary`, `KnowledgeFact.fact_text`,
    `ChatSession.{episodic_summary,rolling_summary,key_topics}`,
    `CuriosityQuestion.{entity,missing,question}`, `MoodHistory.reason`,
    `Relationship.private_thoughts`, `BotDirectMessageThread.messages`,
    `Post.{content,context_snapshot}`,
    `EmailMessage.{from_address,from_name,to,cc,subject}`,
    `EmailContact.display_name`, `Entity.{display_name_ct,aliases_ct}`,
    `JournalEntry.body`, `Task.description`, `Goal.description`, and
    `CalendarEvent.description`.
  - **Server/daemon AEAD (`EncryptedText` / `data_encryption`)**:
    `LLMGeneratorSettings.api_key`,
    `ApplicationSettings.{hf,civit,openai}_api_key`,
    `PushSubscription.auth`, and
    `DiscordGatewayMessageLog.{incoming_text,reply_text}`.
- **Post-quantum sealed embeddings**: `KnowledgeFact.embedding_enc`,
  `ConversationTurn.embedding_enc`, and `EmailBodyChunk.embedding_enc`
  use **ML-KEM-1024 (NIST FIPS 203) + HKDF-SHA256 + AES-256-GCM**
  (IND-CCA2), with backward-compatible read support for legacy TenSEAL
  CKKS ciphertexts.
- **Per-DEK entity blind index**: `entity_resolver.py` derives 128-bit
  HMAC-SHA256 lookup keys per user from the active DEK
  (`PURPOSE_ENTITY_INDEX`), with optional explicit
  `AIRUNNER_ENTITY_LOOKUP_KEY` fallback (never the JWT secret).
- **Post-quantum portable sync signatures**: Portable snapshots
  (`projects/uwuchat/server/portable/`) default to **ML-DSA-87 (NIST
  FIPS 204)** (`schema_version=2`, `algorithm="ml-dsa-87"`), retaining
  read-only v1 Ed25519 verification and rejecting algorithm downgrades.
- **Local Node secrets & backups**: Local Node stores OpenRouter API keys
  in the OS keyring or `air2:` AEAD under an owner-only (`0o600`)
  `.local-secret.key`, and supports passphrase-encrypted backups
  (`AIRBKP1`: Argon2id + HKDF-SHA256 + AES-256-GCM).
- **DB-at-rest disk encryption**: The cloud VM provider's instances use
  the provider's default volume encryption.  The PostgreSQL data directory
  is on an encrypted block device.

### Transport (TLS)

- **Client → Server**: TLS 1.3 terminated at the CDN/edge + cloud load
  balancer (`X25519MLKEM768` hybrid post-quantum key exchange,
  `TLS_AES_256_GCM_SHA384`).  The FastAPI application itself listens on
  plain HTTP inside the Docker network.
- **Server → PostgreSQL**: TLS is **not** enabled for the app-to-DB
  connection within the Docker network.  The database is on the same
  Docker overlay network, so traffic does not leave the host.  For
  production, the `sslmode=require` connection parameter can be added
  to `DATABASE_URL` if the DB is moved to a separate host.

### Data Encryption Key (DEK) Management

- Each account receives a random 256-bit DEK wrapped with an **Argon2id**
  KEK (`time_cost=3, memory_cost=65536 KiB, parallelism=4`) using
  HKDF-SHA256 + AES-256-GCM (`air2:`), or wrapped client-side under the
  A3 client-keys scheme (`/api/v1/auth/capsize/{unlock,client-keys/*}`,
  mounted on both hosted and Local Node).  See
  [`wiki/encryption-architecture.md`](encryption-architecture.md).
- Active DEKs and unwrapped PQ/FHE secret contexts live in process-local
  LRU caches with sliding TTL; the WS message loop re-resolves the DEK
  per-message via `ws_dek_scope`.
- Logout, password reset, A3 key migration/recovery, refresh-token replay
  detection, and account deletion evict the DEK cache, PQ/FHE context
  cache, and Redis relay DEK cache.

---

## 3. Rate Limiting

### HTTP Routes

All HTTP auth routes use `slowapi` with IP-based rate limiting via
`@limiter.limit(...)` (see
[`extensions/auth/server/limiter.py`](../extensions/auth/server/limiter.py)):

| Route | Limit | File |
|---|---|---|
| `/stripe/checkout` | 10/hour | `stripe_routes.py` |
| `/stripe/portal` | 20/hour | `stripe_routes.py` |
| `/stripe/admin/refund` | 60/minute | `stripe_routes.py` |

### WebSocket / LLM Streaming

WebSocket connections bypass FastAPI's HTTP middleware, so `slowapi`
does not apply.  Per-account rate limiting is implemented as a
sliding-window counter in
[`server/src/airunner_engine/api/ws_rate_limiter.py`](../server/src/airunner_engine/api/ws_rate_limiter.py):

| Path | Limit | Key | File |
|---|---|---|---|
| `/stream` (LLM chat) | 30 msg/min per account | `account_id` | `llm_stream_routes.py` |
| `/events` (RPC calls) | 120 calls/min per account | `account_id` | `events.py` |

### WebSocket Frame Size

| Setting | Value | Rationale |
|---|---|---|
| `ws_max_size` | 16 MiB (16,777,216 bytes) | Set explicitly on both `uvicorn.Config` call sites (`api_server.py`, `server_thread.py`). The largest legitimate payload is a Konva canvas document (serialized JSON with layer data, history states, and embedded images). 16 MiB accommodates complex canvases while preventing memory exhaustion from a maliciously oversized single frame. Without an explicit cap, the limit depends on whichever `websockets`-library default ships with the current uvicorn dependency — a moving target that could silently change across upgrades. |

**Rationale for limits:**

- **30 msg/min**: An average message takes ~2 seconds to type.  A burst
  of 30 messages in a minute is already extremely fast for human
  interaction.  This prevents a single account from saturating the LLM
  backend while being transparent to normal use.
- **120 RPC calls/min**: The RPC path handles settings CRUD,
  conversation listing, and admin queries.  Bursts are expected (e.g.
  loading the conversation list on page load), but 2 calls/second is a
  generous ceiling.

Both limiters are keyed on `account_id` (resolved from the WebSocket JWT
in `Sec-WebSocket-Protocol: bearer.<jwt>` or legacy `?token=`), not IP
address, so shared-NAT users are not penalised and a single account
cannot bypass the limit by cycling IPs.

**Caveat:** The sliding-window counters live in an in-process ``dict``
(``ws_rate_limiter.py``).  They reset on server restart and do **not**
share state across multiple server processes.  For a single-instance
deployment this is acceptable; if the app is scaled to >1 replica, the
limiter must be replaced with a shared store (e.g. Redis) or a
database-backed counter.

---

## 4. Resource Guard Registry

The generic settings RPC path (`rpc_settings.py`) exposes CRUD
operations on any database model via the resource-store pattern.
Registered guards (see
[`projects/uwuchat/server/security/__init__.py`](../projects/uwuchat/server/security/__init__.py))
constrain what non-superuser clients can read/write:

| Resource | Guard | Restrictions |
|---|---|---|
| `Chatbot` | `ChatbotGuard` | Identity fields frozen post-creation; `is_system_bot`/`omnipotent_knowledge` stripped; guardrails forced on; delete disabled; non-superuser reads strip prompt/model fields |
| `ApplicationSettings` | `ApplicationSettingsGuard` | Non-superusers read/write only `id` + `detected_language` |
| `LLMGeneratorSettings` | `LLMGeneratorSettingsGuard` | Non-superusers read/write only `id` + `model_path` |
| `PipelineConfig` | `PipelineConfigGuard` | Admin-only CRUD (public-schema resource with operational overrides) |

Resources **without** a registered guard (e.g. `User`, `Conversation`,
`AIRunnerSettings`) are already tenant-isolated by the Postgres schema
mechanism — each authenticated user operates on their own schema's
data.  These resources carry no fields from other tenants or
internal-only configuration.

---

## 5. Access Control

### Authentication

- JWT-based: 15-minute access token + 7-day rotating refresh token (see
  [`extensions/auth/server/jwt.py`](../extensions/auth/server/jwt.py)).
  `AIRUNNER_JWT_SECRET` must be at least 32 bytes unless
  `AIRUNNER_ALLOW_DEV_JWT_SECRET=1` is set for local dev.
- Tokens carry `jti`, `sub` (account ID), `tenant` (fully-qualified
  schema name), `ver` (`token_version`), `type` (`"access"` or
  `"refresh"`), and `dek_unlocked`.
- **Single-use refresh rotation**: `/refresh` consumes the presented
  refresh `jti` and returns a newly rotated `refresh_token`.  Replay of
  a previously consumed refresh token immediately bumps `token_version`
  and evicts cached keys.
- **Single-use OAuth tokens & type binding**: OAuth `state` and
  `oauth_handoff` JWTs carry single-use JTIs, and third-party provider
  state tokens enforce explicit `type` claims (`twitch_state`,
  `steam_state`, `itch_state`).
- **Pre-DEK session validation**: Auth middleware verifies account
  status, `token_version`, and `dek_unlocked` before loading or touching
  any cached DEK.
- **WebSocket authentication**: WS connections accept
  `Sec-WebSocket-Protocol: bearer.<jwt>` (preferred; avoids token
  exposure in proxy logs and browser history) with legacy `?token=`
  fallback, and enforce mid-socket expiry and periodic `token_version` /
  account-status re-checks (`verify_ws_session_active`).
- **OIDC RSA key strength**: Capsize ID token verifiers (server, web
  client, and desktop companion) require RSA public key moduli of at
  least 2048 bits (logging a warning below 3072 bits).

### Authorization

- **Superuser checks**: The `_require_superuser()` helper
  (see [`token_usage_routes.py`](../server/src/airunner_engine/api/routes/token_usage_routes.py))
  is used by all admin-only RPCs (cost/billing, token usage, pipeline
  config, calendar admin, quota management, message deletion).
- **Message deletion** (`_rpc_message_delete`): Gated on superuser
  status.  Per the UwUchat architecture doc, messages are append-only
  for regular users.
- **Tenant isolation**: Each account has its own Postgres schema
  (`tenant_<key>`).  Every WS dispatch applies `ws_tenant_scope` to
  set the active schema before any query executes.  Cross-schema reads
  require a forged JWT with a matching tenant key — the JWT is signed
  server-side.

---

## 6. Vulnerability Scanning

Scanning runs in GitHub Actions.  Every workflow triggers on push to
`master` as well as on pull requests, because this repo commits straight
to `master` in normal operation and a PR-only trigger would silently
never run.

| What | Workflow | Trigger | Fails the build on |
|---|---|---|---|
| Python dependencies (`pip-audit`) | `dependency-scan.yml` | push, PR, Mondays 08:00 UTC | any advisory |
| JS dependencies (`npm audit`) | `dependency-scan.yml` | push, PR, Mondays 08:00 UTC | `--audit-level=high` |
| New dependencies in a PR | `dependency-review.yml` | PR | advisory on an added dependency |
| Container image (Trivy) | `container-scan-on-push.yml` | push, PR | `HIGH`, `CRITICAL` |
| Code (Semgrep + Bandit) | `security-scan.yml` | push, PR | high severity |
| Secrets (gitleaks) | `secret-scan.yml` | push, PR | any detection |

`container-scan-on-push.yml` builds the server image locally and scans
it without publishing.  This exists because `docker-build.yml` only
builds on a release or manual dispatch, so its own Trivy step never runs
for a routine commit.

Suppressions live in `.trivyignore`.  An entry is only valid once both
are confirmed: no fixed package version is available from Debian yet
(empty "Fixed Version" in `trivy image`, checked against the image's
pinned snapshot *and* a live mirror — not merely an unapplied update),
and the affected code path is not reachable by the CVE's attack surface
in this application.  Entries carry a verification date and are
re-checked periodically, since they become fixable as Debian ships
patches.  The file header records the procedure in full.

The pre-commit hook additionally enforces code-style rules (no raw SQL,
no monkeypatches, line length limits) — style, not vulnerability
scanning.

---

## 7. Log Hygiene

- Prompts, conversation bodies, tokens, and secrets are **never**
  logged.  Only counts, IDs, hashes, and state transitions are
  recorded (project policy, enforced by CLAUDE.md).
- Exception messages returned to clients are sanitised through
  `log_and_sanitize` (see
  [`error_sanitizer.py`](../server/src/airunner_engine/utils/error_sanitizer.py)):
  when `AIRUNNER_DEBUG` is not set, all exception detail is replaced
  with `"Internal server error"`.
- The `sanitized_http_exception` helper (see
  [`server_middleware.py`](../server/src/airunner_engine/api/server_middleware.py))
  wraps the sanitizer for HTTP routes.  RPC handlers use
  `_rpc_error_response` which also sanitizes.

---

## 8. Generated-Output Moderation (Hard-Block)

Owner decision (2026-10-10, issue #112): violating **generated**
replies are hard-blocked — never streamed, never stored as the
visible reply.  Flag-and-show was rejected for the public
AI-companion product: a stored flag does not protect the user who
already read the reply.

- **Mode:** `AIRUNNER_OUTPUT_MODERATION = "block"` in
  [`projects/uwuchat/server/conf/settings.py`](../projects/uwuchat/server/conf/settings.py).
  The framework default stays `"flag"`; UwUchat opts into the block.
- **Mechanism:** in block mode the assistant token stream is buffered
  instead of emitted live, the final assembled reply is classified
  with the same `content_risk_classifier` and 0.25 threshold as flag
  mode, and on violation the client receives a `stream_reset`
  followed by a canned safe message as the only visible reply.  A
  clean reply is released as one chunk after the verdict.
- **Tradeoff:** block mode gives up live token streaming for the
  turn.  Streaming-then-retracting was rejected because the violating
  tokens would already have crossed the wire before the verdict.
- **Observability:** an `output_moderation_blocked` event plus
  in-memory outcome counts (`checked`/`passed`/`flagged`/`blocked`).
  Events and counts carry score, tier, categories, and action only —
  never the generated text, per [Log Hygiene](#7-log-hygiene).
- **Failure mode:** a moderation error releases the buffered reply
  unmodified so the turn still completes (fail-open, logged).

---

## 9. Key Contacts

- **Security reports**: [security@uwuchat.com](mailto:security@uwuchat.com)
- **Infrastructure**: cloud VM provider; CDN (edge/DDoS protection)
