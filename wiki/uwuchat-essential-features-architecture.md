# UwUChat essential-features architecture

Date: 2026-12-07. Status: proposed; tracked by the GitHub epic filed from
this document. Scope: close every essential gap found in the 2026-12-07
audit of the zero-account `/chat` workspace and authenticated parity,
without breaking the zero-account, zero-retention promise.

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
5. **Phased delivery.** Foundations (storage, message model) land before
   features that depend on them. Living World, ghost companion, and
   desktop awareness remain gated spikes per `wiki/uwuchat-roadmap.md`.

## Target shape

```
projects/uwuchat/client/
  local_workspace/
    storage.ts        -> thin settings/keys in localStorage/sessionStorage
    idb.ts            -> NEW: IndexedDB store (raw API, conversationsDB pattern)
    types.ts          -> LocalMessage v2 (parts[]), CharacterCard v2
    contextAssembler.ts -> NEW: token-budgeted prompt assembly
    memory.ts         -> NEW: facts + rolling summary + retrieval
    attachments.ts    -> NEW: Blob store, image/file parts
    voice.ts          -> NEW: STT/TTS contract + browser/local backends
    tools.ts          -> NEW: slash-command registry + tool broker contract
    sync.ts           -> NEW: portable sync v2 (tombstones, LWW, pairing)
  hooks/
    useLocalWorkspace.ts -> orchestrates the modules above; no storage logic
    useVoice.ts, useAttachments.ts, useMessageOps.ts -> NEW focused hooks
  components/localchat/  -> UI only; consumes hooks
Authenticated mode reuses the same contracts through server adapters in
projects/uwuchat/client/api/ and projects/uwuchat/server/routes/.
```

### Data model changes

- `LocalMessage` v2: `{ id, role, parts: Part[], createdAt, editedAt?,
  branchedFrom?, error? }` where `Part = {kind:"text",text} |
  {kind:"image",blobId,mime} | {kind:"file",blobId,name,mime}`.
  v1 `content: string` migrates to one text part on first load; export
  format bumps to `schemaVersion: 2` and imports accept v1 and v2.
- `LocalCharacter` v2 (CharacterCard): adds `avatarBlobId?`, `voiceId?`,
  `exampleDialogues[]`, `lore[]`, `toolPermissions`, keeping v1 fields.
  Reuse `extensions/uwu_creator/client/creatorData.ts` templates and the
  SetupWizard avatar step instead of inventing a second creator.
- IDs become UUIDs for sync safety; existing `char-*`/`usr-*` IDs are
  preserved as-is on migration (no rewrite of user history).

### Storage (Phase 0)

IndexedDB database `uwuchat-local` v1, raw API following
`client/src/hooks/conversationsDB.ts`: stores `characters`, `messages`
(index `byCharacter` on `[characterId, createdAt]`), `threads`,
`memories`, `attachments` (Blobs), `summaries`. `localStorage` keeps only
active character id, consent, and non-secret provider settings; API keys
keep the current local/session split. One-time, idempotent migration from
current `localStorage` keys; on quota or IDB failure the composer shows a
persistent storage banner and sending is blocked rather than silently
unsaved. Storage usage is shown in Settings/Data using the existing
`estimateBrowserUwUChatBytes` plus `navigator.storage.estimate()`.

### Context and memory (Phase 0/1)

`contextAssembler` builds each request under a configurable token budget
(default: model context minus 15% reserve, estimated with a chars/4
heuristic calibrated per provider response usage when returned):
system prompt + CharacterCard -> pinned facts -> rolling thread summary
-> retrieved episodic facts (keyword match locally; provider embeddings
only when the user enabled them) -> most recent messages that fit.
When the recent window overflows, older turns fold into the rolling
summary via the user's own provider (cheapest selected model), stored
per thread with source message IDs. Facts are extracted on summary
passes, user-visible, editable, and deletable in a Memory panel; a fact
is never sent to a different character's thread. This replaces the
current full-history resend in `directChatClient.ts`.

### Message operations and search (Phase 1)

Per-message: copy, delete (tombstone), edit own message (editing forks:
downstream replies are kept under a collapsed branch, new generation
continues the edited trunk), regenerate from any assistant message,
retry a failed send in place. Thread search queries the IDB message
index with an in-memory inverted index per character; global search
across characters is a follow-up toggle. All operations work offline.

### Voice (Phase 1)

`voice.ts` contract: `transcribe(audio)`, `speak(text, voiceId)`,
`stop()`. Backends in priority order: Local Node/AIRunner STT+TTS
endpoints, provider endpoint if configured, browser
`webkitSpeechRecognition`/`speechSynthesis` fallback with a visible
"browser voice" label. Mic is opt-in per session with a persistent
recording indicator; speech interrupts on new user input or Stop
(barge-in); TTS reads assistant text only after generation completes or
streams sentence-by-sentence when enabled. Per-character `voiceId`.

### Images and attachments (Phase 1)

Composer accepts image/file attachments (picker, paste, drag-drop),
stored as IDB Blobs with size/type limits and shown as message parts.
Vision input is sent only to providers/models the user selected as
vision-capable; otherwise the UI explains the model cannot see images.
In-chat image generation reuses the authenticated contract in
`projects/uwuchat/client/api/generatedImages.ts`: AIRunner art endpoints
(Z-Image/SDXL when available) with progress, cancellation, and the
result attached as an image part. Generated and attached images are
included in export only with an explicit "include images" choice
(base64 in the v2 backup), with size warnings.

### Tools, web search, and slash commands (Phase 2)

A client-side command registry renders `/` autocomplete from actual
runtime state: `/help`, `/skills`, `/mcp`, `/tools`, `/search`,
`/remember`, `/forget`. Unknown commands produce a local error, never an
LLM call. A `ToolBroker` contract has two implementations:
browser-safe local tools (web search through a user-configured search
endpoint, page fetch with SSRF guards reused from `urlValidation.ts`,
calculator/date) and the server broker (HeadlessCode/MCP via existing
routes) when signed in. Discovery (`/mcp`, `/tools`) lists configured
services and permissions without invoking anything and never exposes
secrets. Per-character `toolPermissions` gate execution; every tool call
and result renders as an inspectable message part. This implements the
roadmap decision to retire the mode dropdown in favour of slash
commands while preserving internal execution policies.

### Sync (Phase 2)

Portable sync v2 layered on the existing encrypted portable bundle:
record-level export with UUIDs, `updatedAt`, and tombstones; merge is
last-writer-wins per record with character/thread conflict copies kept
and surfaced, never silently dropped. Transports in order: (a)
encrypted file export/import (manual, works today plus merge), (b)
paired Local Node sync over loopback with a one-time pairing code,
(c) optional hosted relay only after a separate owner decision.
Desktop companion and browser share state in authenticated mode via the
existing WebSocket: server broadcasts character/message events, clients
refetch deltas by ID. Restart no longer forces full re-login: the DEK
stays wrapped, the client shows an unlock prompt and resumes the session
after password entry; silent `force_logout` logout is removed.

### Authenticated-parity hardening (Phase 2)

- Account recovery: self-service recovery-key generation is prompted at
  first sign-in (skippable with a recorded warning); when SMTP is off the
  forgot-password flow says so in-product and points to recovery key /
  operator `set-password` instead of returning a bare 503.
- Parity test matrix: an automated end-to-end checklist (Vitest +
  scripted live smoke) proving, per provider (OpenRouter BYOK, AIRunner
  Local Node, Ollama): send/stream, image generation, voice round-trip,
  tool call, memory recall across reload, and desktop/browser delta
  sync. A capability is "supported" only with a passing row.

### Gated future phases (Phase 3, spikes only)

Living World (WorldLoop/BotEngine/feed), animated ghost companion rig,
and desktop awareness each start as a time-boxed design spike with an
owner review gate, per the roadmap's "document, do not implement yet"
direction. No production code lands from these issues without a
follow-up implementation issue approved after the spike.

## Testing standard

Every child issue ships happy/sad/bad tests (valid flow; expected
error/empty/boundary; hostile input rejected safely with no partial
write), reuses the repo's Vitest/pytest harnesses, and states measured
results. Bug-class items (storage data loss, DEK logout) start from a
failing reproduction test.

## Issue map

Filed as one epic plus child issues (enhancement label), in dependency
order: storage -> message model/ops -> memory/context -> character v2 ->
voice -> images/attachments -> tools/slash -> sync -> parity/recovery ->
gated spikes. The epic is the index; children carry acceptance criteria.
