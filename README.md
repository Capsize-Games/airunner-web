# AI Runner Web

> Web framework, FastAPI inference server, and React client for AI Runner and UwUChat.

[![License: MIT](https://img.shields.io/badge/Framework-MIT-yellow.svg)](LICENSE)
[![UwUChat: Apache-2.0](https://img.shields.io/badge/UwUChat-Apache--2.0-blue.svg)](projects/uwuchat/LICENSE)
[![Python 3.13.3+](https://img.shields.io/badge/python-3.13.3+-blue.svg)](https://www.python.org/downloads/)
[![GitHub Stars](https://img.shields.io/github/stars/Capsize-Games/airunner-web?style=social)](https://github.com/Capsize-Games/airunner-web/stargazers)

[Report Bug](https://github.com/Capsize-Games/airunner-web/issues/new?template=bug_report.md) · [Request Feature](https://github.com/Capsize-Games/airunner-web/issues/new?template=feature_request.md) · [Security Policy](SECURITY.md) · [Documentation](wiki/Home.md)

![AI Runner web interface showing chat and image generation workspace](images/image.png)

---

## Overview

`airunner-web` is the web framework and server/client stack for AI Runner. It pairs a Python/FastAPI backend (`airunner-engine`) with a React/TypeScript web frontend (`@airunner/client`) and a convention-based extension loader.

The framework supports both local hardware inference (LLMs via `llama.cpp`, speech-to-text, text-to-speech, and image generation) and API-backed inference (OpenRouter, OpenAI, Ollama, and a local `Capsize-Games/airunner` engine). This repository also houses UwUChat (`projects/uwuchat/`), including its browser client (with a zero-account, browser-local `/chat` workspace), server overlay, offline-first Local Node, and optional Qt desktop companion.

### Repository Layout

```text
client/                  React + TypeScript + Vite framework client (@airunner/client, port 5173)
server/                  Python/FastAPI framework backend (airunner-engine, port 8080 / daemon 8188)
projects/uwuchat/        UwUChat application (client, server, local_node, desktop_companion)
projects/uwuchat_hosted/ Optional hosted-profile extension for UwUChat (quotas, credits, identity)
extensions/              Runtime extensions (auth, conversation_inspector, object_storage, persona, social, uwu_creator)
docker/                  Dockerfiles and container entrypoint for local development
scripts/                 Docker wrapper, local dev launchers, test runner, and lint checks
wiki/                    Architecture, encryption, settings, and development guides
```

Framework code (`client/src/` and `server/src/airunner_engine/`) stays independent of product-specific code (`projects/uwuchat/`). Projects reuse framework modules and swap the client root via `AIRUNNER_PROJECT`.

---

## Features

| Feature | Description |
|---|---|
| **LLM Chat** | Local GGUF models via `llama-cpp-python`, local `Capsize-Games/airunner` or Ollama servers, and OpenRouter/OpenAI backends |
| **Voice** | Speech-to-text (`faster-whisper` / `whisper.cpp`) and text-to-speech (OpenVoice / MeloTTS) in edge mode |
| **Image Generation** | Backend support for SDXL and Z-Image Turbo with LoRA and inpainting via Diffusers |
| **AI Agents & Memory** | Configurable personas, three-tier memory, pgvector document RAG, and tool calling |
| **Encrypted at Rest** | Per-user HKDF-SHA256 + AES-256-GCM (`air2:`) column encryption and ML-KEM-1024 + AES-256-GCM sealed embeddings |
| **Multi-Tenant & Local Modes** | Multi-tenant PostgreSQL (`tenant_<key>` schemas) for hosted/dev stacks, single-tenant SQLite for UwUChat Local Node, and a zero-account `localStorage` `/chat` workspace in UwUChat |
| **Extension System** | Convention-based backend routes, models, Alembic migrations, and Vite virtual client modules |

---

## System Requirements

GPU requirements apply to local ML inference (GGUF LLMs, Diffusers image generation, local TTS/STT). API-only and cloud-provider setups run on CPU.

| Component | Minimum (local GPU) | Recommended (local GPU) |
|---|---|---|
| **OS** | Ubuntu 22.04 | Ubuntu 24.04 |
| **CPU** | AMD Ryzen 7 2700X / Intel Core i7-8700K | AMD Ryzen 7 5800X / Intel Core i7-11700K |
| **RAM** | 16 GB | 32 GB |
| **GPU** | NVIDIA RTX 3060 | NVIDIA RTX 4080+ |
| **Storage** | 22 GB SSD | 100 GB+ SSD |
| **Python** | 3.13.3+ | 3.13.3+ |
| **Node.js** | 22+ | 22+ |

---

## Quickstart

### Docker (recommended)

Docker runs PostgreSQL (`pgvector/pgvector:pg16`), Redis, Celery workers, the FastAPI server, and an optional Vite client container with no host Python or Node.js required.

```bash
git clone https://github.com/Capsize-Games/airunner-web.git
cd airunner-web

# Build locally from source (the default Dockerfile pulls private GHCR base images)
BUILD_DEPS_LOCAL=1 AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh build server

# Start the server stack (auto-detects NVIDIA GPU when nvidia-container-toolkit is present)
AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh up

# Also start the Vite dev server on http://localhost:5173
AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh up --client
```

First run prompts for an `OPENROUTER_API_KEY`, generates an `AIRUNNER_JWT_SECRET`, and writes both to `projects/uwuchat/.env`. Setting `AIRUNNER_CODE_HARNESS=0` skips the optional external HeadlessCode sidecar compose override, which is not bundled in this repository.

Open `http://localhost:5173` for the web client. The backend API listens on `http://localhost:8080`.

See [docker/README.md](docker/README.md) for GPU passthrough, local CUDA builds (`LLAMA_WHEEL_SOURCE=local`), model persistence, sibling services, and dev login credentials.

### Logs

Stream server and runtime logs from the Docker container:

```bash
AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh logs server
```

### Local Host Launch

If you have Python 3.13.3+ and Node.js 22+ installed on the host, install the server package in `./venv` (see [Manual Installation](#manual-installation)) and launch the local daemon and Vite client together:

```bash
./scripts/run_web.sh
```

This starts the local daemon on `http://localhost:8188` via `scripts/dev/run_services.sh` and the Vite client on `http://localhost:5173`.

### UwUChat Local Node

To run UwUChat as a single-tenant, SQLite-backed, offline-first local node on `http://127.0.0.1:8188`:

```bash
python -m projects.uwuchat.local_node
```

Local Node connects to a local [`Capsize-Games/airunner`](https://github.com/Capsize-Games/airunner) engine (`http://127.0.0.1:8080/v1` by default, with automatic `loopback_token` discovery from `$AIRUNNER_BASE_PATH/config/loopback_token` or `~/.local/share/airunner/config/loopback_token` and model probing via `/api/v1/uwuchat/local-model/probe-airunner`), Ollama, or OpenRouter. Configure the backend in Settings or via environment variables (`UWUCHAT_LOCAL_NODE_AIRUNNER_BASE_URL`, `UWUCHAT_LOCAL_NODE_AIRUNNER_MODEL`, `UWUCHAT_LOCAL_NODE_AIRUNNER_TOKEN`, or Ollama/OpenRouter equivalents).

See [projects/uwuchat/local_node/README.md](projects/uwuchat/local_node/README.md) for options and bring-your-own-model configuration.

### UwUChat Browser Mode (`/chat`)

When serving the UwUChat client (`AIRUNNER_PROJECT=uwuchat`), `/chat` opens a zero-account browser workspace (`LocalChatWorkspace`) that requires no login or server database:

- Characters, conversation threads, consent acknowledgement (18+ and AI disclosure), and provider settings stay in browser `localStorage`, with an option to keep API keys tab-only in `sessionStorage`.
- The browser sends requests directly to OpenRouter using your own API key, a local `Capsize-Games/airunner` engine (`http://127.0.0.1:8080/v1`), or Ollama (`http://127.0.0.1:11434/v1`).
- Built-in controls export or import workspace JSON backups (excluding API keys by default) and wipe all browser-local UwUChat storage in one action.

---

## Edge vs. Cloud Deployment

The client supports two deployment modes controlled by `VITE_DEPLOYMENT` (defined in `client/vite.config.ts` and read by `client/src/context/DeploymentContext.tsx`):

| Value | Mode | Description |
|---|---|---|
| `edge` | Edge (default) | Local device UI with model selector, TTS/STT controls, VRAM/RAM footer stats, and local settings |
| `cloud` | Cloud / SaaS | Hosted UI that hides local hardware stats, voice toggles, and edge-only settings |

### Build-Time Configuration

```bash
# In projects/uwuchat/.env or your build environment
VITE_DEPLOYMENT=cloud
```

When `VITE_DEPLOYMENT=cloud`, `<EdgeOnly>` hides:

- Model selector, TTS (speaker), and STT (microphone) controls in the chat toolbar
- VRAM/RAM hardware stats in the footer (`FooterStats`)
- Edge-only settings sections (Third-party Services, Image Export, Memory, Keyboard Shortcuts, Prompt Templates, Text-to-Speech, and Speech-to-Text)
- Local-only knowledge base document controls

### Runtime Override (Development)

During development, you can override the build-time default through `localStorage` under the key `airunner_deployment`:

```js
// Switch to cloud mode
localStorage.setItem("airunner_deployment", "cloud");

// Switch back to edge mode
localStorage.setItem("airunner_deployment", "edge");

// Clear the override (revert to build-time default)
localStorage.removeItem("airunner_deployment");
```

Components and extensions can read or change the active mode with `useDeployment()`:

```tsx
import { useDeployment } from "@/context/DeploymentContext";

const { deployment, setDeployment } = useDeployment();
setDeployment("cloud"); // or "edge"
```

---

## Manual Installation

### Backend (`server/`)

Python 3.13.3+ is required (`server/package_metadata.py`). Create a virtual environment at `./venv` if you plan to use `scripts/run_web.sh` or `scripts/dev/run_services.sh`:

```bash
python3.13 -m venv venv
source venv/bin/activate
pip install --upgrade pip setuptools wheel
```

For GPU inference, install PyTorch matching your CUDA toolkit first (for example, CUDA 12.8 as listed in `package/versions.txt`):

```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu128
```

Install the backend package with the extra set you need:

```bash
# Full local ML + Celery stack
pip install -e "./server[server,development]"

# Or lightweight API-only install (no PyTorch/Diffusers)
pip install -e "./server[core,development]"
```

Available extras in [server/package_metadata.py](server/package_metadata.py) include `core`, `server`, `cloud`, `edge`, `desktop`, `development`, `celery`, `llm-native`, `stt-native`, `art-python`, `tts-python`, `search`, `llm-guard`, and `fast-classifier`.

#### Building `llama-cpp-python` with CUDA

```bash
CMAKE_ARGS="-DGGML_CUDA=on -DCMAKE_CUDA_ARCHITECTURES=89;90;120" FORCE_CMAKE=1 \
  pip install --no-binary=:all: --no-cache-dir "llama-cpp-python==0.3.26"
```

`89;90;120` targets Ada, Hopper, and Blackwell GPUs. Omit `-DCMAKE_CUDA_ARCHITECTURES` to auto-detect your local GPU. For Docker GPU builds, see [docker/README.md](docker/README.md#gpu).

### Frontend (`client/`)

```bash
cd client
npm install
npm run dev                     # AI Runner framework UI (http://localhost:5173)
# or:
AIRUNNER_PROJECT=uwuchat npm run dev   # UwUChat UI
```

See [client/README.md](client/README.md) for proxy settings, extensions, and production builds.

---

## Models

No LLM is bundled by default. Point `AIRUNNER_LLM_MODEL_PATH` at a local GGUF file, connect to a local `Capsize-Games/airunner` or Ollama server, or configure an OpenRouter/OpenAI API key. TTS, STT, and image models download on first use when local runtimes are enabled.

| Category | Model | Approximate Size |
|---|---|---|
| **LLM** | Bring your own GGUF, Ollama, or OpenRouter/OpenAI | Varies |
| **Image** | SDXL 1.0 (Base + Inpaint) | ~6 GB |
| **Image** | Z-Image Turbo | ~33 GB |
| **TTS** | OpenVoice / MeloTTS | ~654 MB |
| **STT** | Whisper (`faster-whisper` / `whisper.cpp`) | Up to ~3 GB (`large-v3`) |

Place local art models under `$AIRUNNER_BASE_PATH/art/models/` (default `~/.local/share/airunner/art/models/`).

FLUX.1 [dev] is not bootstrapped automatically because its license is non-commercial. Install it manually only for non-commercial use.

---

## Testing

### Backend Tests (Docker)

`docker-compose.yml` mounts `./server`, `./extensions`, and `./projects` into the `server` container (it does not mount `scripts/`). Run pytest directly inside the container:

```bash
# Default server test suite (excludes eval, integration, slow, and gpu markers)
docker compose exec server python -m pytest server/tests

# Single test file
docker compose exec server python -m pytest server/tests/test_service_bootstrap.py -v
```

Tests that require a database need `AIRUNNER_TEST_DATABASE_URL` pointing to a separate database from `AIRUNNER_DATABASE_URL`. See [docker/README.md](docker/README.md#running-the-tests) for creating `airunner_test`.

### Backend Tests (Local Virtualenv)

From a host virtualenv with `server[development]` installed, `scripts/run_tests.py` exposes unit, runtime smoke, and eval suites:

```bash
./venv/bin/python scripts/run_tests.py --unit
./venv/bin/python scripts/run_tests.py --llm-runtime-smoke
./venv/bin/python scripts/run_tests.py --help
```

### Frontend Tests

```bash
cd client
npm test        # Vitest unit tests
npm run lint    # ESLint
npm run build   # TypeScript typecheck + Vite build
```

---

## Security

See [SECURITY.md](SECURITY.md) for vulnerability reporting and disclosure timelines.

### Encryption at Rest

Sensitive database columns and user embeddings use two layers of authenticated encryption (detailed in [wiki/encryption-architecture.md](wiki/encryption-architecture.md)):

**1. Per-user column encryption (`UserEncryptedText`, `air2:` format)**

Each account has a random 256-bit Data Encryption Key (DEK), wrapped using HKDF-SHA256 + AES-256-GCM under a Key Encryption Key (KEK) derived from the user's password via Argon2id (or client-side under the A3 client-keys flow). Column values are encrypted with domain-separated HKDF-SHA256 + AES-256-GCM (`server/src/airunner_engine/utils/crypto/aead.py`), with `<table>.<column>` bound as Associated Authenticated Data (AAD) where configured.

Encrypted per-user columns include:

| Table | Column(s) | Contains |
|---|---|---|
| `conversations` | `value`, `summary`, `first_user_message` | Conversation transcripts, summaries, and sidebar previews |
| `agent_memories` | `summary` | Rolling character memory narrative |
| `chat_sessions` | `episodic_summary`, `rolling_summary`, `key_topics` | Session summaries and extracted topics |
| `summaries` | `content` | Conversation summary records |
| `conversation_turns` | `content` | Indexed past conversation turns |
| `knowledge_facts` | `fact_text` | Stored facts about the user, character, and world |
| `entities` | `display_name_ct`, `aliases_ct` | Entity names and aliases (`name_lookup_hash` uses an HMAC blind index) |
| `email_accounts` | `credential_ciphertext` | Linked email account credentials |
| `email_messages` | `from_address`, `from_name`, `to_addresses`, `cc_addresses`, `subject` | Synced email metadata |
| `email_body_chunks` | `content_ciphertext` | Indexed email bodies |
| `email_contacts` | `display_name` | Synced contact display names |
| `application_settings`, `llm_generator_settings` | `*_api_key`, `api_key` | Stored provider API keys |
| `journal_entries`, `tasks`, `goals`, `calendar_events`, `posts`, `mood_history`, `relationships`, `curiosity_questions`, `bot_direct_message_threads` | Text/body/note columns | Character and user-linked structured records |

Reads fail closed on unexpected plaintext (`DataEncryptionError`) unless `AIRUNNER_ALLOW_LEGACY_PLAINTEXT_READ=1` is set during a migration window, and remain backward-compatible with legacy Fernet tokens. Writes fail closed when no DEK is present in offline mode or when a global keyring is active; single-tenant edge installs without a DEK fall back to a persistent owner-only key file (`fernet_edge.key`) under `AIRUNNER_BASE_PATH`.

**2. Post-quantum hybrid sealed embeddings (`embedding_enc`)**

To protect stored vectors against embedding-inversion attacks on database dumps, `knowledge_facts.embedding_enc`, `conversation_turns.embedding_enc`, and `email_body_chunks.embedding_enc` are sealed under a per-account **ML-KEM-1024 (NIST FIPS 203) + HKDF-SHA256 + AES-256-GCM** key pair (`server/src/airunner_engine/utils/crypto/pq_embeddings.py`). The secret key is wrapped with the user's DEK, and similarity ranking runs exact `float64` dot products in memory (legacy TenSEAL CKKS rows remain readable during migration).

**Plaintext RAG columns**

Uploaded knowledge-base document chunks (`document_chunks.content` and `document_chunks.embedding`) remain plaintext because pgvector similarity operators require raw float vectors.

**Server keyring (`EncryptedText` / `AIRUNNER_DATA_ENCRYPTION_KEYS`)**

Server/daemon fields without a per-user session (such as `push_subscriptions.auth` and `discord_gateway_message_logs`) use `AIRUNNER_DATA_ENCRYPTION_KEYS` (comma-separated 256-bit base64url keys; the first key encrypts new writes with HKDF + AES-256-GCM and all keys are tried on decrypt for rotation).

Generate a key:

```bash
docker compose exec server python -c \
  "from airunner_engine.utils.crypto import generate_fernet_key; print(generate_fernet_key())"
```

Rotate keys by prepending the new key while keeping the old key for reads:

```bash
AIRUNNER_DATA_ENCRYPTION_KEYS=<new-key>,<old-key>
```

**Threat model summary**

| Threat | Protected? |
|---|---|
| Offline database dump without server access | Yes: encrypted columns and sealed embeddings are ciphertext |
| Embedding-inversion attack on stolen `embedding_enc` columns | Yes: vectors are sealed with ML-KEM-1024 + AES-256-GCM |
| Compromised live authenticated session | No: the session can read its own decrypted data |
| Server operator during server-side password login | No: password-based KEK derivation happens server-side (client-side A3 key derivation mitigates this where enabled; see [wiki/encryption-architecture.md](wiki/encryption-architecture.md)) |
| Third-party LLM provider (OpenRouter/OpenAI) | No: prompts are sent in plaintext when cloud inference is enabled |

### Memory Sanitization

Before writing persistent agent memory or indexed conversation turns, `server/src/airunner_engine/llm/memory_updater.py` strips prompt-injection patterns so untrusted input cannot persist directive overrides into future turns.

### UwUChat Minimal-Retention and Data Controls

In UwUChat browser mode (`/chat`), conversations, characters, and API keys remain in browser storage (`localStorage` / optional `sessionStorage`) and are not stored on Capsize servers; client-side crisis-resource detection runs locally without logging. The UwUChat client serves minimal-retention legal notices at `/privacy` and `/terms` and self-service JSON export and browser-storage erasure at `/data-request` (alongside server-side account export and deletion when signed in to a legacy or self-hosted account).

---

## Agent Memory Architecture

Agents use a three-tier memory design to keep per-turn token usage bounded:

| Tier | Implementation | Token Cost |
|---|---|---|
| **Working memory** | Active context window for the current conversation | Per-turn |
| **Episodic memory** | Session bridge plus recent `ChatSession` episodic summaries | Session start |
| **Semantic memory** | Rolling `AgentMemory` narrative plus `ConversationTurn` index searched via `recall_conversation` | On-demand |

Dynamic per-turn context (recalled facts and conversation history) is kept separate from the static system prompt prefix, and pre-turn history supports `cache_control` prompt caching where the provider supports it.

Uploaded documents in `document_chunks` use pgvector cosine similarity with `intfloat/e5-large` embeddings (or SQLite `float32` vector storage in Local Node). Encrypted personal memory vectors (`knowledge_facts`, `conversation_turns`, `email_body_chunks`) are ranked via the sealed-embedding search path.

---

## Colorado AI Act Notice

Effective February 1, 2026, the [Colorado AI Act (SB 24-205)](https://leg.colorado.gov/bills/sb24-205) regulates high-risk AI systems. If you use AI Runner to make consequential decisions affecting individuals (such as employment screening, loan eligibility, or housing), you may be classified as a deployer of a high-risk AI system with statutory compliance obligations.

Optional features that transmit data to external services include model downloads (Hugging Face, CivitAI), web search (DuckDuckGo), weather lookups (Open-Meteo), and cloud LLM/embedding providers (OpenRouter, OpenAI) when enabled.

---

## CI and Security Scanning

GitHub Actions workflows in `.github/workflows/` run on self-hosted runners (`airunnerweb-ci`):

| Workflow | File | Triggers | Scope |
|---|---|---|---|
| Security Scan | `.github/workflows/security-scan.yml` | Push and PR to `master` | Semgrep (`.semgrep/`) and Bandit (`bandit.yml`) |
| Secret Scanning | `.github/workflows/secret-scan.yml` | Push and PR to `master` | Gitleaks full-history scan |
| Dependency Vulnerability Scan | `.github/workflows/dependency-scan.yml` | Push, PR to `master`, weekly schedule | `pip-audit` and `npm audit` |
| Container Image Vulnerability Scan | `.github/workflows/container-scan-on-push.yml` | Nightly schedule and manual dispatch | Local server image build + Trivy scan |
| Dependency Review | `.github/workflows/dependency-review.yml` | Manual dispatch | GitHub Dependency Review action |

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) and [wiki/Development.md](wiki/Development.md).

## Documentation

- [Wiki Index](wiki/Home.md)
- [Architecture](wiki/Architecture.md)
- [Encryption Architecture](wiki/encryption-architecture.md)
- [Settings Reference](wiki/Settings.md)
- [Docker Local Development](docker/README.md)
- [Client Guide](client/README.md)
- [Server Guide](server/README.md)
- [Extensions Guide](extensions/README.md)
- [UwUChat Local Node](projects/uwuchat/local_node/README.md)
- [UwUChat Desktop Companion](projects/uwuchat/desktop_companion/README.md)

---

## License

This repository uses two licenses across its directory boundaries:

- **Framework and engine** (`server/`, `client/`, `extensions/`, and `projects/uwuchat/desktop_companion/`): MIT License. See [LICENSE](LICENSE).
- **UwUChat product subtree** (`projects/uwuchat/` excluding `desktop_companion/`, and `projects/uwuchat_hosted/`): Apache License 2.0. See [projects/uwuchat/LICENSE](projects/uwuchat/LICENSE) and [projects/uwuchat/LICENSING.md](projects/uwuchat/LICENSING.md).
