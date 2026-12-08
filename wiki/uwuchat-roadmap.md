# UwUChat direction and session roadmap

Updated: 2026-10-04 (login/roster reliability pass). Owner decisions
from the current local development session. This is the continuation
reference for future UwUChat work.

## Scope and priority

The immediate goal is a working local UwUChat that Joe can use and test.
Production readiness is incremental work across later sessions. Do not treat
this document as an instruction to implement every milestone in one session.
Update the status and next steps as work is verified.

The animated companion and optional desktop awareness below are future goals.
The owner explicitly asked to document them rather than implement them now.
The proposed AIRunner Desktop consolidation is also a direction to evaluate;
the owner is not requesting that repository's GUI be removed now.

## Product and repository roles

| Project | Direction | Current constraint |
| --- | --- | --- |
| AIRunner Desktop, `Capsize-Games/airunner`, local checkout `~/Projects/airunnerdesktop` | Preserve the existing repository and its history. Eventually use it as the local model services/daemons repository and retire its old PySide6 GUI. | Leave this repository unchanged during the current UwUChat work. Audit service dependencies before removing GUI code or Qt support. |
| AIRunner Web (private repo), local checkout `~/Projects/airunner` | Keep the existing framework and UwUChat web application for now. | No immediate framework rewrite or repository split. |
| UwUChat desktop | A convenient OS-integrated client for the same UwUChat account, character, and conversations. | Current package uses its own PySide6 shell; it does not launch the old AIRunner Desktop GUI. Its runtime still needs a UwUChat backend. |
| UwUChat browser | Another client for the same UwU and selected backend. | Reuse message formatting and service contracts across clients. |
| Existing web art editor, AIArt/AIRunnerArt | Leave the editor alone for now; revisit separately. | Adding image generation to chat does not require redesigning this editor. |
| Optional UwUChat cloud | A user-enabled hosted account/service, eventually with paid access and included tokens. | Billing, launch, and production hosting are deferred. Local use must not require enabling UwUChat cloud. |

Provider choice belongs to the user: AIRunner local services, Ollama, or an
external API such as OpenRouter. Choosing an external API is separate from
enabling hosted UwUChat. Document the actual network behavior of every
pipeline; a local dialogue model alone does not make embeddings, tools, or
other processing local.

The owner intends UwUChat to be open source and potentially decentralized.
Preserve existing licenses; decide packaging, protocol, and repository changes
explicitly. Self-hosting, portable identity, and decentralized replication are
different capabilities and must not be described as interchangeable.

## One UwU across clients and rooms

- Desktop, browser, and an enabled cloud client represent the same character.
- Discord may use its own persona, instructions, and tool permissions while
  representing that same UwU. Preserve its existing rules.
- Keep conversations separate as rooms. Record their platform, room,
  conversation, account, and character provenance.
- Shared character identity does not mean merging unrelated transcripts or
  granting every platform access to every memory.
- Use one local backend as the first source of truth for desktop and browser.
  Each client needs to receive updates made by the other client, including
  edits to character settings and new messages.
- Optional cloud and multi-device replication need stable IDs, incremental
  synchronization, offline queues, duplicate prevention, conflict rules, and
  explicit encrypted-data/key handling. Existing snapshot portability is not
  proof of continuous synchronization.

## Capabilities to finish locally

1. Sign in, select the existing UwU, send a message, receive a reply, reload
   its persisted history, and resume after a normal restart.
2. Provide a desktop shell with the ghost avatar, tray/floating launcher,
   keyboard access, and a larger chat area. Use Lucide icon controls with
   accessible names and tooltips. Default to the existing UwU theme; retain
   theme selection.
3. Reuse UwUChat's Markdown rendering for word balloons, lists, tables, code
   blocks, and mathematical equations. Keep credentials and service requests
   in the native layer; package renderer assets locally.
4. Let the user select and test AIRunner local inference, Ollama, or an API
   provider. Check secondary pipelines as well as dialogue.
5. Generate images in chat through local AIRunner art endpoints, including
   Z-Image and SDXL when their models and runtime are available. Verify the
   actual endpoints, progress/cancellation, and image attachment behavior.
6. Support text-to-speech and speech-to-text with explicit microphone and
   voice controls, interruption, and selectable local services.
7. Use HeadlessCode and configured MCP services through the existing harness,
   with the character/room's permitted tools and review behavior.
8. Keep desktop and browser history and settings consistent against the
   selected local backend. Test simultaneous use rather than inferring sync
   from the fact that both clients can log in.

These are acceptance goals. Existing code or a configured route is not
equivalent to a successful end-to-end model, image, voice, or tool run.

### Desktop visual direction

On 2026-10-04 the owner rejected the first dark preview and selected
"a polished native messenger with compact controls and real speech bubbles."
The first preview's rectangular message panels, separate mood/refresh row,
large Markdown heading, and oversized composer are not an approved design.

Consolidate character identity and compact Lucide controls in the header.
Use distinct left/right speech bubbles and restrained Markdown typography.
Give the conversation most of the window; the composer starts compact and
grows as the user types. Preserve the UwU theme as the default. Review an
isolated visual preview before installing the next design pass. Do not claim
that passing renderer tests means the visual design has been approved.

The owner selected the **Messenger** mockup and clarified the composer
reference: the important feature is element placement, not rounded corners.
Put the typing area above a compact action row, with send at the far right.
Reuse the existing UwUChat composer and mode/session behavior instead of
inventing a separate desktop version of those rules.

The owner approved the updated Messenger composer mockup on 2026-10-04
("that looks good"). Treat its header, speech bubbles, and text-above-controls
arrangement as the visual reference for implementation. This approval does
not establish native feature parity or successful runtime verification.

Source references are `projects/uwuchat/client/components/chat/input/ChatInputArea.tsx`,
`CodeModePicker.tsx` in the same directory, and the existing `ChatView`
controllers. The current web composer already separates text and its footer;
the desktop preview should preserve that structure. Its code-mode picker is
role-gated, and send/cancel/status come from the existing controllers. A shared
presentational component may be extracted to remove context dependencies,
but moving presentation must preserve those behavioral owners. Audit existing
provider and local/online behavior before adding or removing controls.

### Conversation flow and slash commands

Owner decision, 2026-10-04: retire the user-facing Architect/Code/Ask mode
dropdown. Keep the approved composer layout, but do not treat its earlier
"Off" picker as the final interaction design.

Use one ongoing conversation with the same UwU persona. The user can ask for
an explanation, planning, implementation, or debugging in ordinary language.
Delegate the requested task through the harness without requiring the user
to choose an internal execution mode first. Keep room provenance and existing
task permissions intact; task classification must not grant new access or
silently permit editing, execution, or external actions.

Slash commands provide explicit actions and capability discovery, rather than
renaming the old mode dropdown. Proposed first commands:

- `/help`: list commands actually supported by this deployment.
- `/skills`: show available skills and their descriptions; selecting one
  creates an explicit skill invocation in the current conversation.
- `/mcp`: list configured MCP services, observed availability, and permitted
  tools without exposing endpoint secrets or credentials.
- `/tools`: inspect the tools available to this account and room.

Typing `/` opens searchable keyboard-accessible suggestions. Commands with
arguments retain normal editing, and unknown commands show a useful local
error. Catalog/discovery requests must use actual runtime/configuration data,
not an LLM-generated inventory. Loading, unavailable, and empty states remain
distinct. Querying a catalog does not invoke a tool or change permissions.

The current backend mode setting changes prompts, tool availability,
HeadlessCode execution policy, and GPU inference routing. Inspect those owners
before removing the picker: do not accidentally disable coding delegation or
make read-only tasks writable. Preserve internal execution policies while
decoupling them from a sticky user-facing conversation mode. This interaction
change is planned; slash command routing and automatic delegation are not yet
verified features.

## Identity, social connections, and recovery

The approved direction combines Capsize account identity, social connections,
and UwUChat behind one local service entry point, while keeping their product
responsibilities separate. Account linking requires proof of both identities;
matching email addresses must not automatically merge accounts.

Keep provider credentials encrypted and account-scoped. Separate read and
write permissions. Retain room-specific persona/tool rules. Existing legacy
social connections need explicit ownership assignment before the new
account-scoped interface can expose them.

A normal password change with the old password rewraps the same chat data
encryption key. Recovery keys must also recover that same key. Never persist
a recovery key in cleartext; the server stores only its protected wrapper and
the user saves a newly issued key when it is shown once. A forgotten-password
reset without a recovery method cannot silently promise access to old
encrypted history. Server-side encrypted storage is not automatically
server-blind end-to-end encryption.

## Future animated ghost companion

The visual target is a performed character, with the expressive acting of the
animated clock in *Loki* as a reference for quality. Keep the original ghost
design. Moving, scaling, or bobbing the existing flat image is not the desired
result.

An eventual prototype should compare a rigged 2D character with a stylized 3D
character. Both require animation assets and a performance system. A GPU can
render and blend that performance efficiently; it does not create expressive
acting from a static PNG.

Required character work:

- A deformable body/rig and facial controls for eyes, eyelids, eyebrows or
  their ghost equivalent, mouth shapes, and expressions.
- Authored idle behavior with blinks, gaze, body poses, and varied timing.
- Listening, thinking, speaking, happy, curious, concerned, surprised, and
  resting reactions, with transitions that avoid abrupt pose changes.
- Speech animation using mouth shapes or visemes synchronized to TTS audio.
  Preserve interruption and return to a natural idle pose.
- An animation state system driven by chat and tool events, with restrained
  reactions rather than an LLM producing rendering instructions every frame.
- Modest CPU/GPU use, a reduced-motion option, and paused/reduced rendering
  when hidden or when the user disables animation.

### Procedural performance preference

The owner wants continuous, responsive performance rather than a small set
of repeated preset animations. Evaluate procedural animation as the primary
runtime performance system, with authored poses or clips available as useful
ingredients rather than the entire behavior.

A candidate architecture separates three update rates:

1. **Intent:** chat, audio, tool, and explicitly permitted desktop events set
   attention targets, expression intensity, speaking/listening state, and
   occasional gesture intent. The character does not need an LLM call for
   every animation frame. Smooth, bound, and validate model-derived intent.
2. **Performance:** procedural controllers turn intent into eye direction,
   coordinated head/body movement, blink timing, eyelid and mouth shapes,
   gesture poses, and body deformation. Use damped springs or constrained
   secondary physics for the ghost's body and trailing silhouette. Prefer
   meaningful variation tied to state and timing over random motion.
3. **Rendering:** interpolate those controls and render at the client frame
   rate. Scale quality and update rate to the device. Keep rendering separate
   from inference and capture permissions.

Speech should drive mouth shapes from phoneme/viseme timing and expression
from utterance timing, with smooth transitions when interrupted. Audio
amplitude alone produces an opening/closing mouth, not articulated speech.
Attention should coordinate eye and body movement, avoid continuous staring,
and respect the user's awareness setting. Idle should be a procedural state
with controlled variation, not one visibly repeating loop.

This still needs a well-designed 2D or 3D rig, expression/mouth targets, and
tuned movement constraints. A single flat PNG does not contain those controls
or hidden surfaces. Prototype the rig and motion first; choose GPU/runtime
technology after reviewing whether the performance meets the owner's visual
standard. No procedural animation implementation is requested this session.

Possible 3D asset path: create and rig the ghost in Blender, author body and
facial animation, export a glTF/GLB asset, and evaluate a GPU renderer in the
desktop client. This is a candidate, not a selected client framework or a
commitment to rewrite the app. glTF supports skeleton-driven deformation and
animated morph targets: see the [Khronos skinning tutorial](https://github.khronos.org/glTF-Tutorials/gltfTutorial/gltfTutorial_019_SimpleSkin.html)
and [morph-target tutorial](https://github.com/KhronosGroup/glTF-Tutorials/blob/main/gltfTutorial/gltfTutorial_017_SimpleMorphTarget.md).

The collapsed companion should show the ghost on a transparent desktop
surface, with no rectangular background. The owner observed a black square
behind the current collapsed icon on 2026-10-04. Verify both image alpha and
native window/compositor transparency; a transparent PNG alone does not
prove a transparent desktop surface. The system taskbar/tray icon and the
floating companion surface are separate OS behaviors.

## Future optional desktop awareness and proactive conversation

When the user enables this option, UwU may observe permitted desktop context,
react to what the user is doing, and initiate a conversation. Keep it disabled
by default. This is a future goal, not authorization to capture the desktop,
read other apps, listen to the microphone, or send that context anywhere now.

The intended interaction:

1. The user chooses whether awareness is enabled, which apps/windows may be
   observed, and which inference service may receive the resulting context.
2. The companion displays a visible awareness state and offers pause, mute,
   quiet hours, and immediate disable controls.
3. A bounded context/event layer supplies selected activity changes to the
   character. Start with explicit app/window events; evaluate screenshots or
   accessibility text separately. Do not default to continuous video capture.
4. UwU may react with an expression, a word balloon, and optional speech.
   Rate limits and interruption rules prevent repeated or intrusive prompts.
5. Clicking the balloon opens a response composer or the existing chat.
   Record that exchange with its desktop source and room provenance.
6. The user can inspect what context was retained and remove it. Observation
   permission does not imply permission to execute tools or act in another
   application.

Define retention, sensitive-app exclusions, local processing, and any
external-provider disclosure before enabling capture. Cloud remains optional.

## Session milestones

| Milestone | Acceptance evidence | State on 2026-10-04 |
| --- | --- | --- |
| Local account and recovery foundation | Username/email sign-in, same-key recovery tests, private credential handling | Implemented; guarded recovery tests passed. Owner has not generated a recovery key yet. Owner locked out (forgot password; email reset returns 503 with SMTP off, no CLI reset existed): added operator `set-password` to `extensions/auth/server/manage.py` mirroring email-confirm semantics (strength check, history-loss acknowledgement flag, DEK rotation, session revoke), with 5 tests passing on `airunner_test` and ruff clean. Verified zero encrypted rows in owner tenant (0 conversations/turns/facts/memories; 2 unencrypted characters unaffected), so rotation loses nothing. Reset itself left for the owner to run (they type the new password; no secret handled here). After reset: sign in fresh everywhere, then generate a recovery key. |
| Native chat presentation | Installed desktop app, verified theme/icon controls, Markdown/math render, usable chat/history | Messenger design approved. Shared web/native composer extraction and Docker bundle build complete in source. Shipped same day: app venv converted to editable installs of both repo packages, so the launcher always runs the dev tree (verified imports resolve to repo; no reinstall step). Repo UI verified headless: UwU theme, 2 roster rows, Generate button present/enabled. Added desktop Generate button → create-random-chatbot RPC with bounded ready-poll; RPC rejections now report status + server detail (quota errors visible). Tests: 5 new desktop, 2 new MCP (19/19 MCP pass); ruff clean on all touched files. Live quota pre-check ok True with 1 slot left today — live creation left to the owner. Also fixed a real NameError landmine (missing AccountSettingsDialog import). Caveats resolved same day with owner-authorized sudo: chowned the transcript tree, build output, and 3 preview PNGs to joe; removed the stale root-owned egg-info backup and stale `build/` dir (0 root-owned files remain); re-ran `build_transcript.sh` successfully (fresh joe-owned bundle, same sizes). Transcript rendering itself not yet verified end to end on a real display. Chat polish same day per owner screenshot feedback: replaced the layout-shifting Qt "Thinking…" label with an in-flow typing bubble (3-dot, reduced-motion aware) driven by a dedicated `thinking` payload flag that history reloads never trigger; added round per-side avatars (ghost PNG for bots, initial circle for the user — no photo data exists anywhere: both chatbots' avatar_image empty, accounts has no avatar column, so real user photos need an upload feature as follow-up). Rebuilt the transcript bundle. Tests: 3 new native-view checks (avatars, bubble show/hide, failure clears thinking); 12/12 desktop tests pass headless; ruff clean on touched files; shipped app re-verified (2 rows, Generate present). Product rename same day per owner ("UwUchat", not "UwUChat Companion"): user-visible strings in desktop src + uwuchat-mcp errors, window title, tray/tooltip/dialog text, .desktop Name, new `~/.local/bin/uwuchat` launcher and `uwuchat` console script (old `uwuchat-companion` names kept as aliases; internal module/dist names unchanged; web UI untouched). Single-instance lock path is file-based so the Qt application-name change is safe. Evidence: new maintained branding test failed pre-rename and passes post-rename; 13/13 desktop + 19/19 MCP tests pass; headless smoke of the real window reports title "UwUchat" with 2 roster rows, exit 0. Ruff unavailable on PATH so lint was not re-run (string-only change). Owner report "app doesn't launch" resolved itself — app launched after the usual slow (~25s) Chromium first init; no failure found. Send-failure cluster diagnosed and fixed same day from owner screenshot + server logs. External root cause (owner action needed): the configured dialogue model deepseek/deepseek-v4-flash-0731 returns provider 404 "No endpoints found" (allowed-providers excludes all 28 endpoints, fallback removed) — every generation fails until provider settings or model change; this is milestone-4 (user-selected inference) territory. App bugs fixed around it: (1) thread endpoint leaked the "Available Tools" inspector metadata entry as a ghost chat bubble — load_thread now filters via the shared DatabaseChatMessageHistory._is_metadata_entry plus proactive_trigger (single source of truth; also covers rag_injection/headlesscode_session); existing filter test extended. (2) Real failure cause was swallowed twice (client discarded server content, desktop discarded client message and always showed "may have reached") — sanitizer now returns a safe specific "Model X has no available provider right now." (strict model-id regex, injection-tested), MCP client passes through known-safe server strings with a length cap, desktop shows the real message. (3) Failed sends vanished into the textarea and errors sat under it shifting layout — errors now render as an in-flow transcript bubble (role=alert, theme vars) with the failed user bubble dimmed; no layout widget; failed pending message survives refresh (with server-caught-up dedupe) until the next successful send; send failures trigger one best-effort history reload. (4) Failed user message is never persisted server-side (checkpointer delta lost on generation failure; no trim fired) — accepted: client keeps it visible as unacked instead; server persistence order unchanged. Evidence: 25/25 server unit tests in container (sanitizer + session manager), 21/21 MCP, 14/14 desktop headless (one transient WebEngine failure on first post-rebuild run, green twice since), bundle rebuilt with 0 root-owned files, headless smoke exit 0 (title UwUchat, 2 rows). NOT live yet: server container has no autoreload, so the thread filter + sanitizer need `docker restart airunner-server-1` (warn: restart wipes in-memory DEK, forces password re-entry); desktop/MCP changes load on app relaunch. Owner's failed news message exists only in their composer draft — resend after the model works. Server restart done by me after owner screenshot showed new desktop code running but old server behavior (in-flow bubble rendered = new bundle live; generic error + 2 tool-list bubbles = old server code): `docker restart airunner-server-1`, container Up healthy, new code loaded (restart postdates all edits). Post-restart sockets correctly return force_logout first frame (DEK wiped, as known) — owner must sign in again with password before anything else can be verified live. Thread-filter live check still pending owner sign-in; unit coverage stands. Owner screenshot then confirmed BOTH server fixes live after restart (tool-list bubbles gone, specific "Model deepseek/... has no available provider" error in-flow). Model question answered: nothing ever selected meta/muse-spark-1.3 — dialogue model is deepseek via three agreeing layers (compose override default UWUCHAT_OPENROUTER_MODEL:-deepseek/..., code fallback os.getenv AIRUNNER_LLM_MODEL, July cost experiment still in effect); muse-spark appears nowhere in repo/history/env. Switch is one env var + restart, awaiting owner slug confirmation. Loading splash shipped same day (owner complaint: 30s+ of nothing, no taskbar icon): new LoadingSplash titled window with ghost + status, shown before CompanionWindow construction on primary launches only (secondary/quit paths unaffected), closed when the main window appears; new test_splash.py. Test hardening: avatar + markdown render tests had single-shot-read races (React concurrent commit) exposed under box load — both now poll for their asserted condition via the generalized _wait_for_script waiter (test file 247 lines). Sanitizer strips trailing sentence period from model ids ("0731." wart from owner screenshot) with a test; needs a server restart to go live — batch with the model-switch restart to avoid a second DEK wipe + sign-in. Evidence: 12/12 sanitizer tests in container, 15/15 desktop twice headless, bundle rebuilt (title case fixed, 0 root-owned). Model-picker source implementation completed (2026-10-04): tenant-scoped OpenRouter catalog and selection routes, MCP list/select/chat model support, searchable browser and native companion pickers, default reset, and saved account choices applied across clients. The native transcript bundle rebuilt successfully. The browser project build stops during TypeScript checking on existing repository errors (including missing virtual:extensions declarations and project/framework ChatPanel type mismatches); the new picker and API files did not appear in targeted diagnostics. No tests were run for this handoff. Code was not deployed or restarted. The 18+ account gate for any Muse reply still applies; verify browser and companion behavior manually after the next normal restart. Follow-up same day: MCP blank-select test updated to clear-to-default semantics (28/28 pass); all root-owned build output re-chowned to joe (desktop bundle, client dists, caches — 0 remain outside node_modules trees and other worktrees); browser `vite build` verified green; `tsc -b` cut 179→102 with every touched/new file clean (virtual:extensions d.ts, @extensions paths, TS1294 fixes, dead-code removal, generic popup-panel hook, profile back button, UwuRecord Omit fix, hook tests 17/17 with jsdom). Remaining 102 are pre-existing errors in untouched files (framework tsc itself is 888-red). Server recreated same day via compose with the override applied (plain `docker restart` would have kept the baked deepseek default; note `scripts/docker.sh` passes `-f` without the override file, so it also skips it): `AIRUNNER_LLM_MODEL=meta/muse-spark-1.3-contributor` verified live, container healthy, migrations clean, `GET /api/v1/llm/models` serves (401 unauthenticated as expected). Restart wiped the in-memory DEK as known — owner must sign in again; 18+ age gate and manual verification still pending. DeepSeek purge same day per owner (generic OpenRouter + local Qwen3.5-9B + Ollama only): removed the deepseek provider pin + AIRUNNER_DEEPSEEK_PROVIDER, all deepseek defaults (compose, headlesscode, persona .env in both repos), renamed code mode deepseek-reviewer→reviewer (stored-slug alias kept), review-daemon config → Qwen3.5-9B-Q8_0.gguf (staging copy + 8GB-VRAM fit still owner-open), rewrote AGENTS.md/CLAUDE.md provider docs and the OpenRouter wiki page (renamed), retargeted fixtures. Deliberately kept: dormant 400/reasoning guards (deepseek IDs still selectable), leak-scan vendor list, recorded fixtures, historical plans/logs. Evidence: 197 passed + 5 skipped across affected suites (incl. 2 catalog tests fixed from pre-existing red), ruff unchanged-or-better per file, compose configs validate, tsc holds at 102 with nothing in touched files. Chat outage same day diagnosed: my server recreates omitted docker.sh's AIRUNNER_ENV_FILE export, so the service env_file fell back to root .env, AIRUNNER_PROJECT came up empty, the project pipeline config never loaded, and DIALOGUE fell back to framework-local (model-less sends failed local validation). Fixed by pinning AIRUNNER_PROJECT=uwuchat in the override's server environment + recreating with the export; live DIALOGUE rule verified openrouter/meta-muse-spark-1.3-contributor. Owner must sign in again (DEK wipe) and retry. |
| Shared local account service | PKCE authorization, explicit link, locked SSO followed by same-key unlock, scoped social requests | Backend live checks passed at loopback port 18080; native/web UI validation continues. |
| Current roster regression | Desktop/browser show the owner's existing two characters after restart | Partial fix in source, awaiting owner browser check. Verified read-only: owner tenant holds UwU (id 1) and Aria (id 2), both deleted=false; Chatbot rows carry no encrypted columns so DEK loss does not blank the roster query itself. Root causes addressed: auth restore never tried the refresh token (forced login every 15 min), and roster bootstrap wait hung when the server skipped bootstrap (stale DEK force_logout) instead of falling back to RPC. Added refresh fallback (`extensions/auth/client/sessionRestore.ts`, used by Provider mount) and 5s bootstrap timeout with RPC fallback (`client/src/features/api/bootstrapWait.ts`, used by UwUChat `ChatHistoryPanel`). Focused tests pass (36: sessionRestore, bootstrapWait, Provider, DataRequest). Not yet verified: real owner sign-in, roster render, and restart recovery in the browser. Known gaps: server restart still wipes the in-memory DEK and forces password re-entry (secure by design; needs an unlock prompt instead of silent logout); Chatbot ORM lacks the `deleted` column the roster filter names, so deleted bots would leak into results. Desktop follow-up same day: the installed companion (old build, `~/.local/share/airunner/uwuchat-companion/venv`) hung ~30s on "Checking sign-in…" because `characters()` ignored the server's `force_logout` frame while waiting for bootstrap; fixed in repo (`uwuchat_client.py`, abort with "session expired; sign in again") with 2 new tests, and `uwuchat-mcp` 0.1.0 rebuilt + reinstalled into that venv only (17/17 MCP tests pass there with real deps; login errors now report HTTP status + server detail). Owner's manual sign-in still fails at the app: login endpoint verified healthy (401 in 0.05s for bad creds, account active), so wrong password is the likely cause — still needs the owner to retry; no credentials were touched. RESOLVED same day: live bootstrap returned [] because stale ancestor rows (b701 in owner; d9c31c3eda7b+b701 in anon) sat alongside head 0689, so every tenant transaction died in _ensure_tenant_ready with a RevisionError overlap before any SELECT ran; alembic env.py fileConfig was additionally silencing all app loggers. Deleted exactly those 3 stale rows after verifying all three migrations' effects applied (all columns present); fixed env.py with disable_existing_loggers=False plus a regression test. Live bootstrap now returns UwU + Aria and the desktop shows 2 rows. |
| Local provider, image, voice, and tool parity | Concrete end-to-end runs for the selected local services | Parity harness + PR #30 review fixes landed (`scripts/uwuchat-parity`: 44/44 Vitest; `client`: 239/239 Vitest across 39 suites, 0 app TS errors, `vite build` 1.48s; Docker server/desktop/LocalNode/spike pytest: 89 passed, 4 Postgres-gated `test_recovery_keys` skipped/errored without `AIRUNNER_TEST_DATABASE_URL`). Cross-cutting gates (`check_gates.mjs`): **9/9 PASS** (`egress-inventory` 8 inventoried hosts, all 7 locales `en`/`de`/`es`/`id`/`ja`/`ko`/`pt` at 1,250–1,251 keys, `safari15-build` pinned in both Vite configs with zero regex lookbehind literals). Live matrix (`results/MATRIX.md`, 2026-12-08): 0 pass, 5 fail (AIRunner 401 without token + upstream `legacy_openai_compat` vision gap + Local Node stopped on `:8188`), 20 not-run (requires live BYOK key / `UWUCHAT_PARITY_RUN_INFERENCE=1` / browser & two-client runs); public-copy claims remain explicitly unverified until a live provider run passes. |
| Desktop/browser synchronization | Two clients receive updates without manual refresh, restart/reconnect preserves state | Requires explicit verification and any missing event handling. |
| Ghost animation and transparent companion | Reviewed expressive rig prototype and verified desktop alpha | Planned only. |
| Optional desktop awareness | Owner-controlled observation, proactive balloon/speech, click-to-reply, privacy controls | Planned only. |
| Optional cloud/decentralized synchronization | Opt-in replication and key/conflict/reconnect tests | Planned; billing and launch deferred. |
| AIRunner services-only transition | Independent headless model runs without the retired GUI/Qt dependencies | Evaluation only; no current removal request. |
| Production release | Packaging/update paths, deployment and security review, support/operational readiness | **2026-12-07 Launch Pass:** Owner shifted `uwuchat.com` to zero-account, zero-subscription free software (browser `localStorage` + OpenRouter BYOK OR local `Capsize-Games/airunner` / Local Node). Shipped: (1) full encryption hardening (commit `dce5aef`: HKDF-SHA256 + AES-256-GCM `air2:`, ML-KEM-1024 sealed embeddings, ML-DSA-87 portable sync, refresh rotation, A3 Local Node routes, encrypted DB columns); (2) modern dark-glass `uwuchat.com` landing/nav/footer redesign (`LandingPage.tsx`, `HeroPreviewCard.tsx`, `InstallTabsSection.tsx`); (3) standalone zero-account `/chat` workspace (`LocalChatWorkspace.tsx`, `useLocalWorkspace.ts`, `directChatClient.ts`, `crisisDetector.ts`) with direct browser -> OpenRouter BYOK / `Capsize-Games/airunner` / Ollama SSE streaming, local 18+/AI consent gate, JSON export/import, and 1-click wipe; (4) first-class `Capsize-Games/airunner` engine provider in Local Node (`airunner_probe.py`, `model_validation.py`, `AirunnerChoice.tsx`) + CORS/PNA (`https://uwuchat.com`) & multi-turn `/v1/chat/completions` in `airunnerdesktop`; (5) lowest-liability, bare-minimum-retention `TermsOfService.tsx`, `PrivacyPolicy.tsx`, and browser-local self-service `DataRequest.tsx`. Verified via Vitest (24/24), `vite build`, zero tsc errors in touched files, Python pytest, and live Chromium visual/mobile verification at 1280×800 and 390×844. |

## Continuing in another session

Read this document and the repository's `AGENTS.md`, then inspect the current
diff and actual running services. Preserve uncommitted work. Do not reset a
database or rotate credentials because a previous session did so.

Choose one milestone and state its acceptance checks. Use isolated test
databases; never allow test setup to create accounts or reset schemas in the
owner's database. Keep secrets and recovery material out of logs and docs.

At session end, update the table with concrete evidence, unresolved defects,
and the next useful step. Distinguish source changes, passing tests, installed
packages, and observed runtime behavior. Avoid marking planned capabilities
as shipped or broadening a local milestone into a production launch.

Phase 3 spike reports (2026-12-08, issues #26/#27/#28, owner go/no-go
pending — features remain planned, not shipped):
[living-world spike](uwuchat-spike-26-living-world.md),
[ghost-companion spike](uwuchat-spike-27-ghost-companion.md),
[desktop-awareness design](uwuchat-spike-28-desktop-awareness.md).

Related design references: [essential-features architecture](uwuchat-essential-features-architecture.md)
(tracked by GitHub epic #14), [conversation architecture](../plans/uwuchat-conversation-architecture.md),
[edge/cloud deployment](../plans/edge-cloud-deployment-architecture.md), and
[desktop package](../projects/uwuchat/desktop_companion/README.md).
Those older design docs contain dated details; inspect current code before relying
on their implementation claims.
