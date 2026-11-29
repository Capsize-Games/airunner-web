# AIRunner — Codebase Guide for AI Agents

## Repository layout

```
airunner/
  client/src/              ← AIRunner framework (React)
  server/                  ← AIRunner server (Python / FastAPI)
  projects/uwuchat/        ← UwUchat — the first project built on AIRunner
    server/                ← Server-side project overrides (Python)
    client/                ← Client-side project overrides (React)
  extensions/              ← Optional feature extensions loaded at runtime
  packages/art-panel/      ← @airunner/art-panel: embeddable image-settings panel (React + <airunner-art-settings>)
  scripts/                 ← Dev and CI scripts
```

---

## Wiki

For UwUChat product direction and work spanning sessions, read
`wiki/uwuchat-roadmap.md` before expanding scope. It records owner-approved
priorities, current verification, and deferred companion/architecture goals.

The `wiki/` directory contains living documentation on non-obvious subsystems
(LLM integrations, multi-tenant architecture, extension patterns, and more).
When a task touches LLM integrations, multi-tenant architecture, extension
patterns, or product scope, do a quick scan of `wiki/` for a file relevant to
the area. Skip the scan for scoped bugfixes, tests, and docs edits.

---

## Framework / Project Separation — read this before touching any file

AIRunner is a **framework** for building AI-backed websites, analogous to Django.
UwUchat (`uwuchat.com`) is a **project** built on that framework.

The two must be kept separate. Violating this is the most common mistake to avoid.

### The rule

| Type of change | Where it goes |
|---|---|
| Applies to any site built on AIRunner | `client/src/` or `server/src/airunner_engine/` |
| Specific to UwUchat | `projects/uwuchat/client/` or `projects/uwuchat/server/` |

If you are unsure, ask: *would a hypothetical second site built on AIRunner want
this behavior?* If yes → framework. If no → project.

### How this works (client)

There is no filesystem overlay — `client/vite-plugin-project.ts` (which did
path substitution at build time) was retired in plan phase 3a (issue #256)
because it required both trees in one working copy and could not survive a
repo split. What replaced it is much simpler:

- **The app root is the one genuine swap.** `client/src/main.tsx` imports
  `App` from the virtual module `virtual:app-root`
  (`client/vite-plugin-project-root.ts`), which resolves to
  `projects/uwuchat/client/App.tsx` when `AIRUNNER_PROJECT=uwuchat`, otherwise
  to `client/src/App.tsx`. UwUchat's `App.tsx` is a genuinely different app
  shell (auth, subscription, onboarding, its own route tree) — not a
  variation on the framework's — so a build-time root swap is the right
  shape here, not a shared component with a slot prop.
- **Everything else is not an "override" in the old sense — it is the
  project's own, self-contained copy.** `projects/uwuchat/client/` has its
  own `components/`, `hooks/`, `api/`, `types/`, etc. Once `App.tsx` roots
  the tree, every relative import inside `projects/uwuchat/client/` resolves
  within that same directory by ordinary Vite/Node resolution — no plugin
  involved. A framework file (e.g. `client/src/components/chat/ChatView.tsx`)
  is simply never reached when building for uwuchat, because the product's
  own `App.tsx` never imports it.

Framework files that a project has no reason to reimplement are simply not
duplicated — the project imports them directly via `@/` (see below).
**Never edit a framework file to add UwUChat-specific behavior.** Give
UwUchat its own copy under `projects/uwuchat/client/` instead.

### Import conventions in project files

```ts
// Framework module the project reuses as-is → use @/ alias (resolves to src/)
import { useAutoScroll } from "@/hooks/useAutoScroll";
import { EdgeOnly } from "@/context/DeploymentContext";

// The project's own file, or another project file → relative
import { useChatInference } from "../../hooks/useChatInference";
import { useUwuThread } from "../../hooks/useUwuThread";
```

Never use a relative import in a project file for something that does not
exist in the project's own tree — it will not fall back to the framework
copy (there is no plugin doing that anymore). Use `@/` for that.

### Adding a new project-specific file

Create it under `projects/uwuchat/client/`, at whatever relative path makes
sense within the project's own tree — it does not need to mirror the
framework's layout. Other project files import it with relative paths. If a
framework file needs to call into it (unusual — this would mean the
framework is coupling to the product), add an explicit extension point
(a prop, a hook the project can supply, or a `virtual:extensions` slot)
instead of a filesystem trick.

### Common mistakes

- **Do not edit `client/src/components/...` to add UwUChat behavior.** Give
  UwUchat its own component under `projects/uwuchat/client/components/...`
  instead.
- **Do not remove framework features** from framework files. UwUChat simply
  does not import the framework component it wants to do without; the
  framework must stay complete for a standalone build.
- **Do not use relative imports for framework-only deps in project files.**
  The relative path resolves to a non-existent location inside the project
  directory (there is no fallback) and breaks both TypeScript and the
  runtime import. Use `@/` instead.
- **Do not add `AIRUNNER_PROJECT` checks inside framework code.** Give the
  project its own file instead.

---

## Building

| Command | Result |
|---|---|
| `npm run dev` (no env) | AIRunner framework build |
| `AIRUNNER_PROJECT=uwuchat npm run dev` | UwUchat build |

The Docker setup passes `AIRUNNER_PROJECT=uwuchat` automatically for the
UwUchat deploy.

### Independent per-product builds (issue #258)

`client/` is also published locally as the npm package `@airunner/client`
(see `client/package.json`'s `exports` map, which exposes `src/*`).
`projects/uwuchat/client/` and `projects/airunner-art/client/` each have
their own `package.json`, `vite.config.ts`, `index.html`, and `main.tsx`,
and depend on `@airunner/client` via a `file:` reference — a genuinely
separate, independently buildable Vite project per product, proven with
`npm install && npx vite build` in each
(`docker compose --profile client run --rm client sh -c "cd
/app/projects/<name>/client && npm install && npx vite build"`). This is
the target shape for when these become separate repos; it does **not**
replace the `AIRUNNER_PROJECT` root-swap build above, which is still what
the `client` Docker service and local dev actually run. Don't assume one
mechanism when working on the other — check which `vite.config.ts` is in
play.

---

## What UwUchat changes vs the framework

UwUchat is an AIM-style persistent chat experience, not a productivity tool.
Key differences from the generic AIRunner UI:

- **Chatbot-centric** (not conversation-centric): the sidebar shows UwUs
  (chatbots), not a conversation list. The concept of "conversations" as a
  user-visible object is hidden.
- **No new-conversation button, no message edit/delete**: append-only.
- **Session model**: the backend auto-creates sessions on a 4-hour gap; the UI
  renders all sessions as one continuous thread with subtle time-gap dividers.
- **Stripped settings**: many AIRunner settings panels are hidden or replaced
  with UwUChat-specific ones (e.g. "UwU Preferences" instead of agent settings).
- **UwU Creator**: a character-generation modal unique to UwUchat.

The full design spec is in `uwuchat-conversation-architecture.md`.

---

## LLM Provider — UwUchat

### Where routing is decided

Three layers, applied in this order. Reading only the first two will
tell you the wrong model is serving chat.

1. **Framework defaults** —
   `server/src/airunner_engine/llm/pipeline_defaults.py`.
2. **Project overrides** — `projects/uwuchat/server/ai_pipeline.py`
   (`PIPELINE_CONFIG`), merged over the defaults by `pipeline_loader`
   and cached for the process. Edit this to change models without
   touching framework code.
3. **Per-conversation hook** —
   `projects/uwuchat/server/dialogue_routing.py`, called once per
   request by `request_handling_mixin/_dialogue_routing.py`. It applies
   to `DIALOGUE` only, and it **overrides layer 2**.

### UwUchat is not cloud-only by default

`dialogue_routing.py` reads
`CHAT_PROVIDER = os.getenv("UWUCHAT_CHAT_PROVIDER", "local")`. When that
is anything other than `openrouter`, `_apply_chat_daemon` clears
`use_openrouter` and sets `use_ollama` on `llm_settings`, pointing
`DIALOGUE` at a local Ollama-compatible chat daemon. **Local is the
default; the cloud path is the opt-out**, reached with
`UWUCHAT_CHAT_PROVIDER=openrouter`.

The hook no-ops when the pipeline is already Ollama-routed by env
(`AIRUNNER_LLM_PROVIDER=ollama` + `AIRUNNER_OLLAMA_BASE_URL`, the
LAN/staging style) — that routing is authoritative and already points at
the configured daemon.

So the model table below describes what the **hosted deployment** is
configured to run, not the only thing the code can do. Everything except
`DIALOGUE` goes to OpenRouter regardless; `DIALOGUE` depends on
`UWUCHAT_CHAT_PROVIDER` in the environment you are actually in.

`EMBEDDING` is the one genuine cloud-only dependency —
`projects/uwuchat/server/embedding_provider.py` posts directly to
`https://openrouter.ai/api/v1/embeddings` and is not routed through
`ChatModelFactory`, so neither the env override nor the
per-conversation hook reaches it. There is no local embedding path, which
means RAG and semantic recall need network even when chat does not.
**`projects/uwuchat/server/llm_routing.py` is dead legacy code** — its
`MODEL_ROUTING` dict is only consulted by `pipeline_loader.py` if
`ai_pipeline.py` fails to import, which it never does. Do not read it as a
source of truth; it currently holds stale `meta-llama/llama-3.1-8b-instruct`
entries that are not what actually runs.

| Task | Provider | Model |
|---|---|---|
| `DIALOGUE` (all complexity tiers) | OpenRouter | `meta/muse-spark-1.3-contributor` (see the provider note below) |
| `KNOWLEDGE` (fact extraction) | OpenRouter | `meta/muse-spark-1.3-contributor` |
| `STATELESS` (in-character narration: DMs, room posts, catch-ups) | OpenRouter | `meta/muse-spark-1.3-contributor` |
| `TOOL_CLASSIFICATION` | OpenRouter | `meta/muse-spark-1.3-contributor` |
| `TOOL_EXECUTION` (cheap-model tool-running stage) | OpenRouter | `meta/muse-spark-1.3-contributor` |
| `SUMMARIZATION` | OpenRouter | `meta/muse-spark-1.3-contributor` (disabled by default) |
| Background tasks (`INTRA_SESSION_MOOD`, `ROLLING_COMPRESSOR`, `EPISODIC_SUMMARIZER`, `MEMORY_UPDATER`, `NODE_VALIDATOR`, `CURIOSITY_ENGINE`, `JOURNAL_SUMMARIZER`) | OpenRouter | `meta/muse-spark-1.3-contributor` |
| `EMBEDDING` | OpenRouter (pinned to DeepInfra) | `qwen/qwen3-embedding-8b` |

There are three integrations, and nothing else. **OpenRouter** is the
generic cloud path: any catalog model id routes through
`ChatModelFactory`, with only two narrow provider pins in
`_provider_order_for_model`
(`server/src/airunner_engine/cloud/llm/model_builders.py`) —
`meta/muse-*` to Meta's native endpoint (its only endpoint) via
`AIRUNNER_MUSE_PROVIDER`, and `anthropic/*` / `google/*` to
`google-vertex` per the account data policy. Everything else
auto-routes; do not add per-vendor branches. **Local AIRunner** is the
on-box path: `Qwen3.5-9B` (`Qwen3.5-9B-Q8_0.gguf`) served by the chat
daemon, reached when `UWUCHAT_CHAT_PROVIDER=local`. **Ollama** is the
framework `ModelService.OLLAMA` path (`AIRUNNER_LLM_PROVIDER=ollama`)
through the same AIRunner runtime. No pipeline defaults to, pins, or
special-cases any other vendor.

Meta Muse Spark drives all text-generation pipelines. EMBEDDING uses
`qwen3-embedding-8b`. Token-spend distribution is tracked in
`public.pipeline_token_usage`.

**Do not change UwUchat's production model configuration while working
on something else**, and do not assume a local daemon is available when
writing code that must work on the hosted deployment. That is the real
constraint; "UwUchat never touches a local model" is not true, as the
routing section above explains.

Changes to the cloud path (`server/src/airunner_engine/cloud/`) affect
UwUchat in every configuration. Changes to the edge path
(`server/src/airunner_engine/edge/`) affect it **only** when
`DIALOGUE` is locally routed — which is the default outside the hosted
deployment, so "edge changes do not affect UwUchat" is not a safe
assumption either.

**No offline claim is being made.** Even with `DIALOGUE` local,
`EMBEDDING` is cloud-only and the rest of the pipelines are OpenRouter,
so nothing here amounts to full offline support.

---

## Server side

The server (`server/src/airunner_engine/`) is the framework layer.
All server changes made so far are framework-level additions (session management,
agent-scoped knowledge, pgvector RAG). There is no server-side project-overlay
mechanism yet — if UwUChat needs server behavior AIRunner shouldn't have, use
the existing extension system or create a similar overlay for server routes.

### Where things live (LLM routing internals)

A handful of framework-internal concepts get re-derived by grep every time an
agent session needs them (this list came out of reviewing headlesscode worker
session logs, where it was over half of all `execute_command` calls in one
round). Start here instead of grepping from scratch:

| Concept | Location |
|---|---|
| Tool category classification (which category a tool call falls under) | `server/src/airunner_engine/llm/managers/mixins/tool_classification_mixin/constants.py` (`lookup_tool_category()` — engine built-ins in `_LOOKUP_TOOL_CATEGORY`, then each extension's `tool_category_overrides()`) |
| Categories always included regardless of classification | `server/src/airunner_engine/llm/managers/mixins/tool_classification_mixin/patterns.py` (`ALWAYS_INCLUDE_CATEGORIES`) |
| Native-routed tool categories (bypass the LLM tool-filter stage) | `server/src/airunner_engine/llm/managers/mixins/tool_filtering_mixin/_plan.py` (`_NATIVE_ROUTING_CATEGORIES`) |
| Account/tenant resolution from the current request context | `server/src/airunner_engine/data/tenant.py` (`get_account_id`) |
| Request-handling pipeline stages (where tool defaults get set, where classification is invoked) | `server/src/airunner_engine/llm/managers/mixins/request_handling_mixin/` |

If you find yourself grepping for another framework-internal concept more
than once across sessions, add it here instead of leaving future sessions to
rediscover it.

---

## Environment

We use Docker for both development and production.

- Check server logs: `./scripts/docker.sh logs server`
- Run tests inside Docker:
  ```
  docker compose exec server python scripts/run_tests.py
  ```
- See `docker/README.md` for full setup instructions.

### Auto-restart behaviour

- **Server**: watchdog monitors Python files and restarts the server
  automatically when any `.py` file changes. No manual restart needed.
- **Client**: Vite HMR picks up client file changes automatically.
  No manual restart needed.

---

## Prompt Engineering Rules

**Never use real-world specifics in system prompts or few-shot examples.**

Real people, real artists, real events, real products, named public figures, or
anything from an active test conversation must never appear in prompt files.
Few-shot examples teach style and behavior only. If an example resembles a topic
the bot might actually be asked about, the model treats the example content as
factual knowledge and reproduces it verbatim — or improvises on it incorrectly.

Use abstract, generic placeholders: "an artist", "a collective", "a product",
"a public figure" — never real names.

This applies to all prompt files under `projects/uwuchat/server/` and
`server/src/airunner_engine/llm/managers/prompt_builder/`.

---

## Testing Boundary

- Verify runtime behavior yourself with a local dev launch where possible;
  manual testing is reserved for the hosted/prod deployment.
- Validation order: static analysis, targeted unit tests, linting,
  compilation, then a local launch for behavior changes.
- When a change can only be verified on the hosted deployment, state that the
  user should verify it instead.

---

## Python Code Style

- Maximum line length: 79 characters. Maximum file size: 250 lines.
- Maximum class size: 200 lines. Maximum function size: 20 lines.
- One class per file. Follow PEP 8. Use type hints and docstrings.
- **Never use `# noqa` comments.** Fix the underlying issue instead.
- **Never use stopgaps, shims, or monkeypatches.** Always implement the correct
  first-class solution.

---

## JavaScript / React Code Style

- Functional components and hooks only. One component or hook per file.
- Maximum file size: 250 lines. Maximum component/function size: 50 lines.
- TypeScript types for all props, hook return values, and service interfaces.
- Components must not interact with `localStorage` or `IndexedDB` directly —
  always go through a custom hook.
- Do not suppress lint rules without explicit user approval.

---

## Client-Side Storage

### localStorage — small scalar data only
User preferences, auth tokens, last-known sync timestamps, simple config.

### IndexedDB — everything else
Binary assets, conversation list cache, canvas state.

Use the **raw IndexedDB API** (see `client/src/hooks/conversationsDB.ts` for the
established pattern). Dexie.js is not used in this project.

- All cached data carries an `updatedAt` timestamp; newer wins on conflict.
- Cache reads must be non-blocking — fall back to server fetch if unavailable.

---

## Database (Backend)

- Never use raw SQL. Always generate Alembic migrations:
  ```
  docker compose exec server airunner-generate-migration "your message"
  ```
- Migrations run automatically on API startup — never run them manually.
- All migrations must be idempotent (they run against every tenant schema).
  Probe column existence before destructive DDL:
  ```python
  def _column_exists(table: str, column: str) -> bool:
      conn = op.get_bind()
      return column in [c["name"] for c in sa.inspect(conn).get_columns(table)]
  ```
- Never mutate `alembic_version` manually — create a follow-up revision instead.

---

## Multi-Tenant PostgreSQL

Each authenticated user gets their own PostgreSQL schema (`tenant_<key>`).
Shared data lives in `public`. The `search_path` is set per-connection.

Key constraint: migrations and `_repair_application_schema` run against every
tenant schema independently — see the full rules in `.roo/rules-code/rules.md`.

---

## Security and Privacy

- Never log prompts, conversation bodies, tokens, secrets, or user content.
  Log counts, IDs, hashes, and state transitions only.
- Keep all app-managed files inside `AIRUNNER_BASE_PATH`.
- Client-side: never store sensitive data in IndexedDB. Auth tokens in
  localStorage only.

---

## Development Environment

**Neither Node.js nor Python is installed on the host machine.** All runtime
tooling (`node`, `npm`, `npx`, `tsc`, `python3`, `python`) is available only
inside Docker containers. Never attempt to run these commands directly on the
host — they will not be found. Use Docker to validate code instead of
running interpreters or compilers on the host.

### Server package boundaries (issue #258)

`server/` is pip-installable as `airunner-engine` (`server/package_metadata.py`;
renamed from `airunner-services` — see issue #259 for the import-name
rename, which is separate from this distribution-name one).
`projects/uwuchat/server/pyproject.toml` declares `uwuchat-server`, a real
package that depends on `airunner-engine>=6.0.0` — proven locally with
`pip install -e ./server[server] && pip install -e ./projects/uwuchat/server`,
which resolves the dependency for real (not just via the ambient
`PYTHONPATH` the Docker image sets for dev). `uwuchat-server`'s
`package-dir`/`packages.find` settings deliberately keep the existing
`projects.uwuchat.server.*` import path unchanged — no import rewrites were
needed. `projects/airunner-art` has no server code of its own (cloud-only,
routes through the shared engine), so it has no equivalent package.

---

## Committing

- A pre-commit hook enforces code rules. Never use `--no-verify`.
- Solo-developer project — commit straight to `master`. No feature
  branches or pull requests required.

### If the pre-commit hook fails

1. Stash immediately before touching anything:
   `git stash -u -m "[checkpoint]" && git stash apply`
2. Confirm the stash exists (`git stash list`), then fix and retry.
3. After three failed attempts, stop retrying the same approach, report the
   violations, and propose an alternative path forward.
