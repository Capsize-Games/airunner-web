# UwUChat essential-features architecture

Date: 2026-12-07. Status: proposed; tracked by GitHub epic #14
(`Capsize-Games/airunner-web`). Scope: close every essential gap found in
the 2026-12-07 audit of the zero-account `/chat` workspace and
authenticated parity, without breaking the zero-account, zero-retention
promise.

## Principles

1. **One contract, two transports.** Every capability is defined once as a
   project-level contract under `projects/uwuchat/client/` and implemented
   twice: browser-local (direct provider calls + IndexedDB) and
   server-backed (existing engine routes). No UwUchat behavior is added to
   framework files (`client/src/`, `server/src/airunner_engine/`); generic
   primitives (IndexedDB helper, SSE parser) may live in the framework
   only if a second AIRunner site would want them unchanged.
2. **Local-first, server-optional.** `/chat` must work fully with no
   Capsize server. Server mode adds sync and shared state, never a
   requirement to chat.
3. **No silent data loss.** Every persistence or provider failure surfaces
   in the UI at the point of action. Swallowed quota/storage errors are
   defects.
4. **Privacy by partition.** Memory, attachments, and sync payloads stay
   in the browser or in the user's own Local Node unless the user
   explicitly exports or pairs a device. Crisis detection stays local.
   No silent background cloud spend or uninventoried network egress.
5. **Phased delivery.** Foundations (storage, message model, provider
   capability probing) land before features that depend on them. Living
   World, ghost companion, and desktop awareness remain gated spikes per
   `wiki/uwuchat-roadmap.md`.

## Cross-cutting invariants

Every child issue under epic #14 must satisfy these repo-grounded rules:

1. **Two distinct local services — never conflate them.**
   - **`Capsize-Games/airunner` engine** (`airunnerdesktop`, default
     `http://127.0.0.1:8080`): local inference daemon exposing
     OpenAI-compatible `/v1/*` AND native `/api/v1/art/*`, `/api/v1/stt/*`,
     `/api/v1/tts/*`, `/api/v1/llm/*`, authenticated via `X-AIRunner-Token`
     / `Authorization: Bearer`, with `https://uwuchat.com` CORS + Private
     Network Access enabled. `urlValidation.ts` currently appends `/v1`;
     add a sibling `validateDirectOrigin(kind, rawUrl)` so `/v1/*` and
     `/api/v1/*` derive from one validated origin.
   - **UwUChat Local Node** (`projects/uwuchat/local_node`, default
     `http://127.0.0.1:8188`): single-tenant SQLite UwUChat server
     (`AIRUNNER_OFFLINE_MODE=1`) with A3 client-keys, `AIRBKP1` encrypted
     archives, and `uwuchat.character` portable bundles. It does not yet
     emit `https://uwuchat.com` CORS/PNA headers; paired browser sync (#22)
     must add explicit paired-origin CORS/PNA on Local Node.
2. **7-language i18n parity.** Every new user-visible string in `/chat`
   and UwUChat ships in all seven locale bundles (`en`, `de`, `es`, `id`,
   `ja`, `ko`, `pt` under `projects/uwuchat/client/i18n/`), with no
   hardcoded English UI copy.
3. **Older tablet & non-secure-context compatibility.** Preserve the
   `safari15` build target in `client/vite.config.ts` (no regex lookbehind
   literals). Generate UUIDs via a `crypto.getRandomValues` UUIDv4 helper
   rather than bare `crypto.randomUUID()` (absent on Safari < 15.4 and
   plain-HTTP LAN origins). Feature-detect `navigator.storage?.estimate`,
   `BroadcastChannel`, and `webkitSpeechRecognition`.
4. **Privacy, Data Request, and egress alignment.** Any change to browser
   storage, retention, or outbound origins must update
   `projects/uwuchat/client/components/legal/DataRequest.tsx` (export +
   1-click wipe), `PrivacyPolicy.tsx`, and the network egress inventory
   (per `projects/uwuchat/LOCAL_ARCHITECTURE.md`).
5. **Append-only vs `/chat` mutability boundary.** Authenticated persistent
   companion mode retains its append-only conversation contract (per
   `AGENTS.md` and `wiki/security-posture.md`) unless the owner explicitly
   lifts it; authenticated mode gains copy, retry, and thread search
   without mutating historical turns. Browser-local `/chat` explicitly
   supports edit-with-branch (preserving the original branch) and local
   soft-delete tombstones (for privacy cleanup and sync).
6. **Blob and URL security hygiene.** Validate uploads by MIME + magic
   bytes; never render untrusted SVG/HTML attachments inline; revoke every
   `URL.createObjectURL` on unmount/character switch. Keep local-engine
   URL validation (`urlValidation.ts`, loopback/LAN allowlist) strictly
   separate from public-URL SSRF protection (loopback/RFC1918/link-local/
   metadata denylist, enforced server-side when proxying fetches).

## Target shape

```text
projects/uwuchat/client/
  local_workspace/
    storage.ts          -> thin settings/keys in localStorage/sessionStorage
    idb.ts              -> NEW: IndexedDB store (raw API, conversationsDB pattern)
    uuid.ts             -> NEW: Safari 15 / HTTP-safe UUIDv4 helper
    types.ts            -> LocalMessage v2 (parts[]), CharacterCard v2, ModelCapabilities
    urlValidation.ts    -> validateDirectOrigin + validateDirectBaseUrl
    contextAssembler.ts -> NEW: token-budgeted prompt assembly
    memory.ts           -> NEW: facts + rolling summary + retrieval
    attachments.ts      -> NEW: Blob store, image/file parts, AIRunner art client
    voice.ts            -> NEW: STT/TTS contract + AIRunner/provider/browser backends
    tools.ts            -> NEW: slash-command registry + ToolBroker contract
    sync.ts             -> NEW: portable sync v2 (encrypted envelope, merge, pairing)
  hooks/
    useLocalWorkspace.ts -> orchestrates the modules above; no raw IDB/LS logic
    useVoice.ts, useAttachments.ts, useMessageOps.ts -> NEW focused hooks
  components/localchat/  -> UI only; consumes hooks
```

Authenticated mode reuses the same contracts through server adapters in
`projects/uwuchat/client/api/` and `projects/uwuchat/server/routes/` (plus
top-level route modules registered in `projects/uwuchat/server/route_specs.py`).

### Data model changes

- `LocalMessage` v2:
  `{ id, role, parts: Part[], reasoning?, createdAt, updatedAt, editedAt?,
  deletedAt?, parentId?, branchId?, error?, usage? }` where
  `Part = {kind:"text",text} | {kind:"image",blobId,mime,name?} |
  {kind:"file",blobId,name,mime} | {kind:"tool_call",callId,name,args} |
  {kind:"tool_result",callId,name,output,sources?,error?}`.
  Reserving `tool_call`/`tool_result`, `reasoning`, `updatedAt`,
  `deletedAt`, and branch links in v2 avoids a v2->v3 migration in Phase 2.
  v1 `content: string` migrates to one text part on first load; export
  format bumps to `schemaVersion: 2` and imports accept v1 and v2.
- `LocalCharacter` v2 (`CharacterCard`): adds `avatarBlobId?`, `voiceId?`,
  `exampleDialogues[]`, `lore[]`, `toolPermissions`, `updatedAt`,
  `deletedAt?`, keeping all v1 fields and mapping cleanly to server
  `PortableCharacter` fields (`projects/uwuchat/server/portable/character_schema.py`).
  Reuse trait/emoji/species lists from `extensions/uwu_creator/client/creatorData.ts`
  and trait seeds from `extensions/uwu_creator/client/uwuTemplates.ts`
  (noting `UWU_TEMPLATES` has no name/bio/systemPrompt, so `/chat` composes
  deterministic prompt presets plus optional LLM-assisted card fill when a
  provider is connected). Note `SetupWizard.tsx` no longer mounts an avatar
  step; the legacy `projects/uwuchat/client/components/setup/AvatarStep.tsx`
  only reads a data URL for server upload, so client-side square crop/resize,
  MIME/magic-byte validation, and IDB Blob storage are built cleanly in
  `CharacterModal` and rendered wherever initial-letter avatars appear.
- `ModelCapabilities`: `{ id, contextLength?, supportsVision?,
  supportsTools?, pricing? }`, populated by `probeDirectProvider` from
  OpenRouter `/v1/models` (`context_length`, `architecture.input_modalities`,
  `supported_parameters`), Ollama `/api/show`, and AIRunner `/api/v1/llm/models`,
  with user-editable overrides in Provider Setup.
- IDs become UUIDv4 (`uuid.ts`) for sync safety; existing `char-*`/`usr-*`/
  `greet-*` IDs are preserved as-is on migration (no rewrite of user history).

### Storage (Phase 0 — #15)

IndexedDB database `uwuchat-local` v1, raw API following
`client/src/hooks/conversationsDB.ts`: stores `characters`, `messages`
(index `byCharacter` on `[characterId, createdAt]`), `threads`,
`memories`, `summaries`, `attachments` (Blobs), and `drafts` (optional
per-character unsent drafts). `localStorage` keeps only active character
id, consent, user persona scalar prefs, and non-secret provider settings;
API keys keep the current local/session split.

- One-time, idempotent migration from current `localStorage` keys; on
  quota or IDB failure the composer shows a persistent storage banner and
  sending is blocked rather than silently unsaved.
- **`/data-request` and `/privacy` parity:** `estimateBrowserUwUChatBytes`,
  `exportBrowserWorkspaceJson`, and `clearAllBrowserUwUChatData` move to
  async IDB-aware implementations and `DataRequest.tsx` is updated to await
  them. 1-click Wipe deletes `uwuchat-local` completely via
  `indexedDB.deleteDatabase` and preserves the post-wipe zero-footprint
  invariant. `PrivacyPolicy.tsx` and the UwU starter greeting update from
  `localStorage`-only wording to `IndexedDB` + `localStorage`/`sessionStorage`.
- **Multi-tab safety:** `BroadcastChannel` (with `localStorage` event
  fallback for older Safari) notifies sibling tabs on wipe or write so a
  background tab cannot resurrect wiped data.
- Storage usage is shown in Settings/Data using `estimateBrowserUwUChatBytes`
  plus feature-detected `navigator.storage?.estimate?.()`.

### Context and memory (Phase 0/1 — #17)

`contextAssembler` builds each request under a configurable token budget
(default: resolved `ModelCapabilities.contextLength` minus 15% reserve,
falling back to a user-editable default such as 8,192 tokens when unknown,
estimated with a chars/4 heuristic calibrated by provider `usage` when
returned): system prompt + user persona + CharacterCard (accepting optional
`exampleDialogues`/`lore` slots so #18 plugs in without circular dependency)
-> pinned facts -> rolling thread summary -> retrieved episodic facts
(local keyword match by default; local Ollama/AIRunner or cloud OpenRouter
embeddings only when the user explicitly enables them with local-vs-cloud
disclosure) -> most recent messages that fit (with conservative token
budgets for image parts and truncated tool outputs).

- **Cost and privacy guard:** Automatic rolling summarization and fact
  extraction using a BYOK cloud provider spend the user's credits; expose
  an explicit opt-in/toggle and summarizer-model override in Provider Setup
  with backoff on failure (no silent background credit burn).
- Facts are stored per character in IDB `memories`, user-visible, editable,
  pinnable, and deletable in a Memory panel; a fact is never sent to a
  different character's thread. This replaces the current full-history
  resend in `directChatClient.ts`.

### Message operations and search (Phase 1 — #16)

Scoped to `/chat` (preserving authenticated mode's append-only contract
except for copy, retry, and read-only search):

- Per-message: copy, soft-delete (tombstone `deletedAt`, excluded from
  context and active views), edit own message (editing forks: downstream
  replies are kept under a collapsed branch via `parentId`/`branchId`, new
  generation continues the edited trunk), regenerate from any assistant
  message, retry a failed send in place.
- Thread search queries the IDB `byCharacter` index with an in-memory
  inverted index per character, match highlighting, and jump-to-message;
  global search across characters behind a toggle. All operations work
  offline.

### Chat UX parity, streaming, and safety (Phase 1 — #29)

Closes the day-to-day companion UX gaps between `/chat` and authenticated
UwUChat:

- **Reasoning/thinking streams:** parse `delta.reasoning` /
  `delta.reasoning_content` and `<think>...</think>` blocks in
  `directChatClient.ts`, store on `LocalMessage.reasoning`, and render a
  collapsible thinking disclosure (never leaking raw `<think>` tags from
  Qwen3.5 / DeepSeek / OpenRouter reasoning models into the reply bubble).
- **Streaming ergonomics:** reuse `@/hooks/useAutoScroll` with a "Jump to
  latest" control instead of forcing `scrollIntoView` on every token;
  auto-growing composer textarea; persisted per-character drafts; code-block
  copy buttons; accessible in-app confirmation dialogs replacing
  `window.confirm` for Wipe/Clear.
- **Session & persona continuity:** message timestamps + subtle time-gap
  dividers (matching UwUChat's continuous-thread model), optional local
  User Persona (display name / pronouns fed to `contextAssembler`), theme
  selection + `prefers-reduced-motion` support.
- **Multilingual crisis detection:** extend `crisisDetector.ts` (strictly
  local, zero network/logging) from English-only to all 7 supported UI
  languages (`en`, `de`, `es`, `id`, `ja`, `ko`, `pt`).

### Voice (Phase 1 — #19)

`voice.ts` contract: `transcribe(audio)`, `speak(text, voiceId)`, `stop()`,
emitting `idle | listening | thinking | speaking` state events.

- Backends in priority order:
  1. `Capsize-Games/airunner` engine endpoints via `validateDirectOrigin`:
     `POST /api/v1/stt/transcribe` (multipart upload), `POST /api/v1/tts/synthesize`
     (`audio/wav` response), `GET /api/v1/{stt,tts}/models`, and optional
     WS `/api/v1/tts/ws` (matching `airunnerdesktop`).
  2. User-configured OpenAI-compatible voice endpoint (explicitly disclosed
     in Provider Setup + egress inventory).
  3. Browser `webkitSpeechRecognition` / `speechSynthesis` fallback with a
     visible "browser voice" label (gracefully degraded on Firefox / iOS
     Safari where `webkitSpeechRecognition` is absent).
- Encode mic recordings to 16 kHz mono PCM WAV in-browser via Web Audio
  before uploading to local STT so Chrome (`audio/webm`) and Safari
  (`audio/mp4`) behave identically.
- Mic is opt-in per session with a persistent recording indicator; speech
  interrupts immediately on new user input, mic activation, or Stop
  (barge-in); revoke audio Blob URLs on completion/switch/unmount. Only
  soft-depends on `voiceId?: string` on `LocalCharacter` (not blocked on
  full CharacterCard v2 UI).

### Images and attachments (Phase 1 — #20)

- Composer accepts image/file attachments (picker, paste, drag-drop),
  validated by MIME + magic bytes (no inline SVG/HTML execution), stored
  as IDB Blobs with size/type caps and thumbnails, rendered as message
  parts with `URL.revokeObjectURL` cleanup.
- **Vision input:** sent as OpenAI multimodal `content` parts only when
  `ModelCapabilities.supportsVision` is true (or explicitly confirmed by
  the user); otherwise the UI explains before send rather than silently
  dropping images. Note: `airunnerdesktop`'s
  `services/src/airunner_services/api/routes/legacy_openai_compat.py`
  currently stringifies `message["content"]` — OpenRouter and vision
  Ollama models work immediately, while `Capsize-Games/airunner` local
  vision must stay marked unsupported until that upstream route accepts
  multimodal content arrays.
- **In-chat image generation:** targets `Capsize-Games/airunner`'s actual
  art job API via `validateDirectOrigin` (NOT `generatedImages.ts`, which
  is only an authenticated `GET /api/v1/uwuchat/images/<date>/chat_*.png`
  fetcher): `GET /api/v1/art/models`, `POST /api/v1/art/generate`,
  `GET /api/v1/art/status/{job_id}`, `GET /api/v1/art/result/{job_id}`,
  `DELETE /api/v1/art/cancel/{job_id}` (matching the server bridge in
  `projects/uwuchat/server/tools/image_tools/_art.py`), supporting Z-Image
  and SDXL with progress, cancellation, failure states, and attaching the
  resulting PNG as an IDB Blob image part.
- Export v2 includes images only via explicit "include images" choice
  (base64 in backup) with size warnings.

### Tools, web search, and slash commands (Phase 2 — #21)

- Client-side command registry renders searchable, keyboard-accessible `/`
  autocomplete from actual runtime state: `/help`, `/skills`, `/mcp`,
  `/tools`, `/search`, `/image`, `/remember`, `/forget`. Unknown commands
  produce a local error and never trigger an LLM call.
- `ToolBroker` contract with two transports:
  1. **Browser-local broker:** offline-safe utilities (calculator, date,
     memory `/remember`/`/forget`, local image command) work with zero
     network. Networked `/search` and page fetch cannot fetch arbitrary
     public sites from browser JS due to CORS, and `urlValidation.ts` is a
     loopback/LAN *allowlist* (the inverse of a public-URL SSRF guard).
     Therefore networked search/fetch requires either (a) a user-configured
     CORS-enabled search API endpoint (explicitly disclosed in Provider
     Setup + egress inventory) or (b) routing through a connected local
     service (`Capsize-Games/airunner` / Local Node) where genuine
     server-side SSRF + DNS-rebinding guards (`url_safety.py`) apply.
  2. **Server broker (authenticated / Local Node):** existing HeadlessCode
     and MCP routes.
- Discovery (`/mcp`, `/tools`) is read-only and never exposes secrets.
  Per-character `toolPermissions` gate execution; every call and result
  renders as inspectable `tool_call` / `tool_result` parts. Retiring
  `CodeModePicker.tsx` preserves its `is_superuser` gate and internal
  read-only vs writable execution policies.

### Sync (Phase 2 — #22, #23)

Three distinct formats exist today and must be bridged explicitly rather
than conflated:
- `/chat` `LocalWorkspaceBackup` v1 (plaintext JSON, overwrite-only),
- Server/Local Node `PortableBundle` (`uwuchat.character` v1 JSON +
  optional ML-DSA-87 `SignedSnapshot`, `projects/uwuchat/server/portable/`),
- Local Node `AIRBKP1` (Argon2id + HKDF-SHA256 + AES-256-GCM tar archive).

**`/chat` portable sync v2 (#22):**
- Record-level export with UUIDs (`portable_id` = character UUID, legacy
  IDs preserved), `updatedAt`, and `deletedAt` tombstones; LWW per record
  with character/thread conflicts surfaced as conflict copies, never
  silently dropped; re-importing the same bundle is idempotent.
- **Browser-encrypted export envelope:** WebCrypto `PBKDF2-SHA256` (high
  iteration count) or bundled Argon2id WASM + `HKDF-SHA256` +
  `AES-256-GCM` with versioned header AAD (no custom crypto; API keys
  excluded by default), plus a clean adapter to/from `uwuchat.character`
  `PortableBundle` so characters move cleanly between `/chat` and Local
  Node.
- Transports in order: (a) encrypted file export/import with merge,
  (b) paired Local Node sync over loopback with a one-time pairing code,
  device list/revocation, and explicit paired-origin CORS/PNA on Local Node
  (`https://uwuchat.com` -> `http://127.0.0.1:8188`), (c) optional hosted
  relay only after a separate owner decision.

**Authenticated desktop/browser delta sync and DEK unlock (#23):**
- Server broadcasts character/message mutation events over `/api/v1/events`;
  web and desktop companion apply deltas by ID (refetch fallback on gap).
- **DEK unlock:** `events.py` already sends `encryption_unlock_required`
  (close `4403`) for A3 accounts and `capsize.ts` has `unlockCapsizeLogin`.
  Change ONLY the stale-DEK-cache branch (`reason: "encryption_session_expired"`,
  `events.py` lines 344–350) from `force_logout` to an unlock-required
  state/endpoint while preserving `force_logout` for
  `session_expired_or_revoked` (line 382) and keeping A3 unlock-secret
  separation per `projects/uwuchat/CLIENT_KEYS_CONTRACT.md`.
- **Deleted-bot roster leak:** `Chatbot` ORM
  (`server/src/airunner_engine/database/models/chatbot.py`) currently lacks
  a `deleted` column despite roster/export queries filtering on it; add an
  idempotent multi-tenant Alembic migration + ORM column.

### Authenticated-parity hardening (Phase 2 — #24, #25)

- **Account recovery (#24):** `RecoveryKeyPanel` (in `SettingsModal.tsx`),
  `/recover-password`, and the `5/hour` limiter on `/password-reset/recovery`
  already exist. Close the remaining loop: (a) add a recovery-key step to
  `SetupWizard.tsx` (skippable with a persisted warning badge in Settings),
  (b) expose a public `smtp_enabled` capability flag so `ForgotPasswordPage`
  shows SMTP-off guidance (recovery key + operator `set-password`) *before*
  submission instead of failing with a bare 503, and (c) align copy with
  `CLIENT_KEYS_CONTRACT.md` (no promise of encrypted history recovery
  without a recovery key).
- **Parity test matrix (#25):** automated end-to-end checklist (Vitest +
  scripted live smoke under `scripts/`) proving, per provider (OpenRouter
  BYOK, `Capsize-Games/airunner` engine, Ollama): send/stream, reasoning
  rendering, context/memory recall across reload, image generation,
  attachment vision (honestly reflecting `airunnerdesktop` multimodal
  status), voice round-trip, tool/search call, export/import merge,
  desktop/browser delta sync, network egress inventory, and 7-locale i18n
  completeness. A capability is "supported" only with a passing row.

### Gated future phases (Phase 3, spikes only — #26, #27, #28)

Living World (`WorldLoop`/`BotEngine`/feed — building on existing schema
fields in `Chatbot`), animated ghost companion rig, and desktop awareness
each start as a time-boxed design spike with an owner review gate, per the
roadmap's "document, do not implement yet" direction. No production code
lands from these issues without a follow-up implementation issue approved
after the spike.

## Testing standard

Every child issue ships happy/sad/bad tests (valid flow; expected
error/empty/boundary; hostile input rejected safely with no partial
write), reuses the repo's Vitest/pytest harnesses, covers all 7 i18n
locales for new UI strings, and states measured results. Bug-class items
(storage data loss, DEK logout, `Chatbot.deleted` leak) start from a
failing reproduction test.

## Issue map

Tracked in epic #14 in dependency order:
- **Phase 0:** #15 (IndexedDB + `/data-request`), #17 (context assembler,
  `ModelCapabilities`, memory)
- **Phase 1:** #16 (message ops/v2 schema/search), #29 (`/chat` UX parity,
  reasoning, persona, multilingual crisis), #18 (CharacterCard v2/avatars),
  #19 (voice), #20 (attachments, vision, AIRunner art)
- **Phase 2:** #21 (slash commands, tool broker, search; retire mode
  picker), #22 (portable sync v2 + Local Node pairing), #23 (authenticated
  delta sync, DEK unlock, `Chatbot.deleted`), #24 (account recovery loop),
  #25 (automated parity matrix capstone)
- **Phase 3 (owner-gated):** #26 (Living World spike), #27 (ghost
  companion spike), #28 (desktop awareness design)
