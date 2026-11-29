# Desktop Bot Port Reference

A commit-pinned inventory of UwUchat's bot behaviour, written so the
Desktop port can be planned against what the code actually does rather
than against what the docs claim.

**Pinned at:** `66cd6ba2c6ef6bace013816d397964e9082bc8c0` (2026-09-16).
Everything below was read at that commit. Re-verify before relying on a
line number; module paths are more stable than lines.

**Scope:** documentation only. No runtime behaviour was changed to
produce it, and no live or cloud inference was run. Where a capability's
current state is uncertain, that is stated rather than guessed.

---

## 1. How routing actually works

Three layers decide which model serves a request. They are easy to
confuse, and two of them contradict the repository's own prose.

| Layer | File | Lifetime | Authority |
|---|---|---|---|
| Framework defaults | `server/src/airunner_engine/llm/pipeline_defaults.py` | process | lowest |
| Project overrides | `projects/uwuchat/server/ai_pipeline.py` (`PIPELINE_CONFIG`) | process | merged over defaults |
| Per-conversation hook | `projects/uwuchat/server/dialogue_routing.py` | per request | highest, for `DIALOGUE` only |

`pipeline_loader.load_pipeline()` merges defaults → project → DB
overrides, caching the result for the process. `ModelRouter` applies the
`DIALOGUE` rule to `llm_settings` once per request; then the
request-handling mixin calls the project hook
(`request_handling_mixin/_dialogue_routing.py:92`) which may override it
again.

### Two corrections to existing documentation

**`CLAUDE.md` says UwUchat is cloud-only and that no local/edge
inference path is used. That is not what the code does.**
`dialogue_routing.py:65` reads
`CHAT_PROVIDER = os.getenv("UWUCHAT_CHAT_PROVIDER", "local")`, and
`_apply_chat_daemon` then clears `use_openrouter` and sets `use_ollama`
on `llm_settings`. **Local routing is the default**; the cloud path is
the opt-out, reached by setting `UWUCHAT_CHAT_PROVIDER=openrouter`.

This matters for the port in two ways. The local-daemon path already
exists and is exercised, so a Desktop build is not starting from zero.
And any statement of the form "UwUchat only runs on OpenRouter" should
be read as describing the hosted deployment's *configuration*, not the
code's capability.

**`llm_routing.py` is dead.** `projects/uwuchat/server/llm_routing.py`
is consulted by `pipeline_loader.py` only if `ai_pipeline.py` fails to
import, which it does not. Its `MODEL_ROUTING` dict holds stale model
names. Do not revive it; do not read it as a source of truth.

### Cloud dependency that does not have a local path

`EMBEDDING` is the exception to everything above.
`projects/uwuchat/server/embedding_provider.py` posts directly to
`https://openrouter.ai/api/v1/embeddings` and is **not** routed through
`ChatModelFactory`, so neither the env override nor the per-conversation
hook affects it. It requests 1024-dim output to match `EMBEDDING_DIM` in
`document_chunk.py`, and is gated by a Redis-backed distributed limiter
(`airunner_engine.cloud.distributed_limiter`).

**Port consequence:** every capability marked *pgvector* below is
offline-blocked until a local embedder exists. This is the single
largest cloud dependency in the bot stack.

---

## 2. Pipelines

From `PIPELINE_CONFIG` at the pinned commit. Every text pipeline points
at `deepseek/deepseek-v4-flash-0731` (an experiment running since
2026-07-27); `EMBEDDING` uses `qwen/qwen3-embedding-8b`.

| Pipeline | Purpose | Notes for the port |
|---|---|---|
| `DIALOGUE` | main chat turn | subject to the per-conversation hook; `max_tokens` pinned to `DEFAULT_MAX_OUTPUT_TOKENS` |
| `PROMPT_REWRITE` | query rewriting | |
| `TOOL_CLASSIFICATION` | which tool categories to expose | see §4 |
| `TOOL_EXECUTION` | cheap-model tool-running stage | `max_tokens` 1024, above the 800 top-tier ceiling |
| `SUMMARIZATION` | conversation summary | disabled by default |
| `STATELESS` | in-character narration (DMs, room posts, catch-ups) | |
| `CHARACTER_CREATION` | UwU Creator | one call generates a whole persona |
| `KNOWLEDGE` | fact extraction | |
| `EMBEDDING` | vectors | **cloud-only, see §1** |
| `INTRA_SESSION_MOOD` | mood drift within a session | background |
| `ROLLING_COMPRESSOR` | context compression | background |
| `EPISODIC_SUMMARIZER` | episode summaries | background |
| `MEMORY_UPDATER` | memory writes | background |
| `INTERJECTION` | unprompted turns | background |
| `NODE_VALIDATOR` | response validation | |
| `CURIOSITY_ENGINE` | questions at session end | background |
| `JOURNAL_SUMMARIZER` | first-person journal entries | |
| `TOOL_CATEGORIES` | not a pipeline — disables `conversation`, `image` | |

---

## 3. Capabilities, modules, and tests

Test IDs are given so each behaviour can be checked during the port.
The **Eval** column distinguishes deterministic tests (doubles, no
model) from ones that need a real model — the latter cannot gate a
Desktop build without an inference budget.

| Capability | Implementation | Tests | Eval |
|---|---|---|---|
| Dialogue turn | `llm/managers/`, `workflow_manager.py` | `server/src/airunner_engine/tests/unit/test_llm_stream_routes.py` | deterministic |
| Per-conversation routing | `projects/uwuchat/server/dialogue_routing.py` | `projects/uwuchat/server/tests/test_dialogue_routing.py`, `test_ai_pipeline_routing.py`, `test_ai_pipeline_env_provider.py` | deterministic |
| Output budget | `ai_pipeline.py` + `api/routes/llm_runtime.py` | `projects/uwuchat/server/tests/test_dialogue_token_ceiling.py` | deterministic |
| Context compression | `llm/rolling_compressor.py` | `server/tests/test_rolling_compressor_tool_names.py` | deterministic |
| Conversation summary | `llm/managers/` summarization path | `tests/unit/test_conversation_summarization.py`, `server/tests/test_conversation_summarization_format.py` | deterministic |
| Episodic summary | `llm/episodic_summarizer.py` | `tests/unit/test_episodic_summarizer.py` | deterministic |
| Session model | `llm/session_manager.py` | `tests/unit/test_session_manager.py` | deterministic |
| Fact extraction | `llm/knowledge_extractor.py` | `server/tests/test_fact_lifecycle.py`, `test_fact_date_extractor.py`, `test_fact_date_pipeline.py`, `test_fact_relation_linker.py` | deterministic |
| Fact filtering / safety | `llm/safety/` | `server/tests/test_knowledge_filters.py`, `test_delete_knowledge_safety_gate.py`, `test_sensitive_fact_filter_write_path_integration.py` | deterministic |
| Knowledge recall | `llm/tools/knowledge_tools/` | `tests/unit/test_knowledge_tool_signals.py`, `server/tests/test_conversation_recall_cross_tenant.py` | deterministic |
| RAG retrieval | `llm/rag_mixin.py`, pgvector store | `server/tests/eval/test_knowledge_retrieval_scale.py` | **real model** |
| Mood | `llm/intra_session_mood.py`, `llm/mood/`, `prompt_builder/mood.py` | `server/tests/test_mood_kaomoji.py`, `test_mood_prompt_context.py` | deterministic |
| Memory updates | `llm/memory_updater.py` | `server/tests/test_memory_updater.py` | deterministic |
| Curiosity | `llm/curiosity_engine.py` | `server/tests/test_curiosity_engine_pii_masking.py`, `tests/unit/test_world_curiosity_engine.py` | deterministic |
| Interjection | `llm/interjection_engine.py` | `server/tests/test_interjection_scoping.py` | deterministic |
| Complexity gate | `llm/complexity_scorer.py` | `tests/unit/test_complexity_gate.py` | deterministic |
| Tool classification | `llm/managers/mixins/tool_classification_mixin/` | `server/tests/test_tool_classification_triggers.py`, `tests/unit/test_tool_category_switch_stability.py` | deterministic |
| Tool filtering / routing | `llm/managers/mixins/tool_filtering_mixin/` | `tests/unit/test_tool_filtering_reconciliation.py`, `test_tool_only_fallback_routing.py` | deterministic |
| Tool execution | `llm/managers/mixins/` execution nodes | `tests/unit/test_tool_execution_node.py`, `test_tool_execution_stage_events.py`, `test_forced_tool_execution_policy.py` | deterministic |
| PII masking | `llm/pii/` | `tests/unit/test_pii_integration.py`, `server/tests/test_pii_masking_llm_egress_integration.py` | deterministic |
| Response quality | — | `server/tests/eval/test_response_coherence_eval.py`, `test_response_repetition_eval.py`, `test_response_truthfulness_eval.py`, `test_agent_*_eval.py` | **real model** |

`server/tests/eval/` is the real-model set, but **the directory is not
the boundary — the marker is.** Twelve of its fourteen files carry
`@pytest.mark.eval` and are deselected by the CI filter `-m "not gpu and
not gui and not eval and not integration"`. Two do not:
`test_knowledge_retrieval_scale.py` and `test_prompt_tier_survival.py`
carry no `eval` marker at all, so they run under that filter. Verified
at the pin: the scale file produced 12 errors in a run that was
supposed to have excluded it.

**Known-broken at the pin:** that same scale suite does not run —
`scale_test_support.py` passes a `KnowledgeFact(embedding=)` kwarg the
model no longer has (issue #228). So the RAG rows above have **no
currently-passing coverage**, which the port should not mistake for
"covered".

---

## 4. Tools

Framework tools live in `server/src/airunner_engine/llm/tools/`;
UwUchat adds its own under `projects/uwuchat/server/tools/`.

| Project tool | Depends on |
|---|---|
| `calendar_tools/` | DB |
| `code_tools/` | headlesscode sidecar (external service) |
| `consciousness_tools.py` | DB, pgvector |
| `email_tools.py` | DB, Celery, external mail (JMAP) |
| `journal_tools.py` | DB |
| `mattermost_tools.py` | external Mattermost |
| `task_tools.py` | DB |
| `weather_tools/` | external HTTP |

Category assignment for a tool call is in
`tool_classification_mixin/constants.py` (`_LOOKUP_TOOL_CATEGORY`);
always-on categories in `patterns.py` (`ALWAYS_INCLUDE_CATEGORIES`);
categories that bypass the LLM filter in `tool_filtering_mixin/_plan.py`
(`_NATIVE_ROUTING_CATEGORIES`).

**A tool absent from these tables is invisible to the model even when
registered.** That failure mode has recurred; it is the likeliest
single source of "the ported bot silently cannot do X".

---

## 5. Dependencies to resolve before an offline Desktop build

Separated as the ticket asks, because they have different answers.

### Cloud

- **Embeddings** — no local path at all (§1). Blocks RAG, semantic
  recall, and the consciousness tools.
- **Text generation** — already has a local path via
  `dialogue_routing.py`. Not a blocker.
- **OpenRouter catalog/pricing** — `llm/openrouter_catalog.py`,
  `llm/pricing.py`. Cost accounting only; degrade rather than port.

### Database

PostgreSQL with pgvector, multi-tenant by schema
(`tenant_<key>`), resolved per connection. Facts, conversation turns,
memory, documents and chunks all live there. A single-user Desktop build
does not need tenancy, but the code assumes a tenant context exists —
`data/tenant.py` (`get_account_id`) and `ws_tenant_scope` are the two
places that assumption is enforced.

### Celery + Redis

Background cognition is scheduled work: `projects/uwuchat/server/tasks/`
holds email indexing, headlesscode polling, random-chatbot generation
and the Beat schedule. A Desktop build needs either a local broker or a
different scheduler; the task bodies themselves are ordinary functions.

### Auth

The `extensions/auth` extension (argon2 + JWT + multi-tenancy) gates
every route and the WebSocket. Desktop has one user and no network
boundary, so this is a candidate for replacement rather than port — but
note that tenant resolution is currently downstream of it.

---

## 6. Provenance and licensing — for owner review, not decided here

- Root `LICENSE` is MIT (Copyright (c) 2024 Capsize Games).
  `server/package_metadata.py` and both `package.json` files declare
  MIT, so the tree is internally consistent at this pin.
- **Prompts are source.** The system prompts and few-shot examples under
  `projects/uwuchat/server/` and
  `server/src/airunner_engine/llm/managers/prompt_builder/` carry the
  product's voice and are the main thing a port would be copying. They
  are committed and MIT by the root license; confirm that is intended
  before publishing them in a differently-licensed Desktop artifact.
- **No private prompts or production conversations are reproduced in
  this document**, per the ticket. Capabilities are described by module
  and test ID only.
- **Uncommitted sources at the pin** — the working tree carried
  modifications to `dialogue_routing.py`, `system_bot_prompt.py`,
  `seed.py`, `tool_registry.py`, `prompt_builder/mood.py` and several
  client files, plus untracked `voice_anchors.py`,
  `consciousness_tools.py`, `mood_registers.py` and `tasks.py`. This
  inventory describes **committed** behaviour. The port should not
  assume those land unchanged, and the owner should decide whether any
  of them are part of the frozen baseline.

---

## 7. Capability → port issue mapping

No Desktop port issues exist in this repository yet, so these are
**proposed** groupings rather than links. Each is sized to be portable
independently.

| Group | Capabilities | Blocked by |
|---|---|---|
| P1 Core turn | dialogue, routing, output budget, session model | — (local path exists) |
| P2 Context | rolling compression, conversation + episodic summary | P1 |
| P3 Facts | extraction, filtering, lifecycle, keyword recall | DB |
| P4 Semantic recall | RAG, pgvector store, consciousness tools | **local embedder** |
| P5 Affect | mood, interjection, curiosity | P1, scheduler |
| P6 Tools | framework tools, per-tool project deps (§4) | varies |
| P7 Background cognition | memory updater, journal, Beat schedule | scheduler |
| P8 Privacy | PII masking, encryption at rest | — |

P4 is the one with a hard external blocker. P7 needs a scheduling
decision before any of its bodies can be ported.

---

## 8. Open questions for the owner

1. Is the hosted deployment's `UWUCHAT_CHAT_PROVIDER` actually set to
   `openrouter`? The default is `local`, so if it is unset in
   production, production is not running the configuration the docs
   describe. I did not inspect any deployment to answer this.
2. Should the frozen baseline include the uncommitted work in §6, or
   only what is committed at the pin?
3. Is a local embedding model in scope for Desktop v1, or is P4
   deferred? Everything semantic depends on the answer.
4. `TOOL_EXECUTION` is configured at `max_tokens` 1024, above the 800
   top-tier output ceiling. Intentional for a tool-running stage, or
   drift?
