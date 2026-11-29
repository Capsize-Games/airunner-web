# Security Posture

> **Last updated:** 2026-10-10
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

- **Column-level encryption** via Fernet (see
  [`wiki/encryption-architecture.md`](encryption-architecture.md)):
  - `AgentMemory.summary` — **encrypted**
  - `Conversation.value` — **encrypted** (via `UserEncryptedText`)
  - `Conversation.summary` — **encrypted**
  - `KnowledgeFact.fact_text` — **encrypted** (via `UserEncryptedText`)
- **DB-at-rest disk encryption**: The cloud VM provider's instances use
  the provider's default volume encryption.  The PostgreSQL data directory
  is on an encrypted block device.  This is **not** documented in any
  early-onboarding wiki page as of this writing.

### Transport (TLS)

- **Client → Server**: TLS terminated at the CDN/edge + cloud load
  balancer.  The FastAPI application itself listens on plain HTTP
  inside the Docker network.
- **Server → PostgreSQL**: TLS is **not** enabled for the app-to-DB
  connection within the Docker network.  The database is on the same
  Docker overlay network, so traffic does not leave the host.  For
  production, the `sslmode=require` connection parameter can be added
  to `DATABASE_URL` if the DB is moved to a separate host.

### Data Encryption Key (DEK) Management

- Per-user DEKs are derived from the account password via PBKDF2 and
  stored in a process-local LRU cache (see
  [`wiki/encryption-architecture.md`](encryption-architecture.md)).
- DEK cache has a configurable TTL (sliding expiry); the WS message
  loop re-resolves the DEK per-message via `ws_dek_scope` so cache
  expiry does not silently break decryption.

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

Both limiters are keyed on `account_id` (resolved from the JWT in the
WebSocket query string), not IP address, so shared-NAT users are not
penalised and a single account cannot bypass the limit by cycling IPs.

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

- JWT-based: access token + refresh token (see
  [`extensions/auth/server/jwt.py`](../extensions/auth/server/jwt.py)).
- Token carries `sub` (account ID), `tenant` (fully-qualified schema
  name), and `type` (`"access"` or `"refresh"`).
- WS connections authenticate via `?token=` query parameter (browsers
  cannot set custom headers on WebSocket upgrade).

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
