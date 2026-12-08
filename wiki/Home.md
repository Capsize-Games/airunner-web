# AI Runner Web Wiki

Documentation index for `airunner-web`: the Python/FastAPI backend (`airunner-engine`), React/TypeScript frontend (`@airunner/client`), extension system, and UwUChat product overlay.

The stack supports local hardware inference (`llama.cpp` GGUF LLMs, Diffusers image generation, Whisper STT, OpenVoice/MeloTTS) and API-backed providers (a local `Capsize-Games/airunner` engine, Ollama, OpenRouter, and OpenAI).

---

## Quick Start

### Docker (recommended)

```bash
git clone https://github.com/Capsize-Games/airunner-web.git
cd airunner-web

# Build locally from source (skips private GHCR base images)
BUILD_DEPS_LOCAL=1 AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh build server

# Start the server stack and Vite client (http://localhost:5173)
AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh up --client
```

### Local Host (Python 3.13.3+ and Node.js 22+)

Install the backend package into `./venv` (`pip install -e "./server[server,development]"` or `./server[core,development]`), then start the local daemon (`http://localhost:8188`) and Vite client (`http://localhost:5173`):

```bash
./scripts/run_web.sh
```

### UwUChat Local Node

Run UwUChat as a single-tenant, SQLite-backed, offline-first local node on `http://127.0.0.1:8188`:

```bash
python -m projects.uwuchat.local_node
```

See the root [README](../README.md) and [Docker Local Development](../docker/README.md) for full setup, GPU passthrough, and test instructions.

---

## Documentation

### Getting Started
- **[Installation](Installation-instructions.md)** — Source installation and dependency setup
- **[Docker Local Development](../docker/README.md)** — Compose stack, GPU passthrough, model volumes, and running tests
- **[AI Runner Manual](AI-Runner-Manual.md)** — User guide for the web UI
- **[Settings](Settings.md)** — Configuration options and environment variables
- **[FAQ](FAQ.md)** — Frequently asked questions

### Features & Inference
- **[LLM Chat](AI-Runner-Manual.md#llm-chat)** — Local GGUF LLMs via `llama.cpp`, plus OpenRouter, OpenAI, and Ollama backends
- **[Stable Diffusion / FLUX](Stable-Diffusion.md)** — Image generation with SDXL, FLUX, and LoRA
- **[Knowledge System](Knowledge-System.md)** — Long-term memory and fact retention
- **[RAG Search](Rag-Search.md)** — Document-based knowledge retrieval (PDF, EPUB, Markdown)
- **[Text-to-Speech](Text‐to‐Speech.md)** — Local text-to-speech synthesis
- **[Fine-Tuning](Fine-Tuning.md)** — Customizing LLM behavior with LoRA adapters

### AI Agents & Tools
- **[Tool & Agent System](Tool-Agent-System.md)** — Tool and agent architecture for the LLM
- **[Agents](Agents.md)** — Creating and managing custom AI agents
- **[Tools](Tools.md)** — LLM tool calling (search, knowledge, utilities)
- **[Workflows](Workflows.md)** — Workflow templates

### Architecture & Security
- **[Architecture](Architecture.md)** — System design (FastAPI backend and React frontend)
- **[Encryption Architecture](encryption-architecture.md)** — Per-user HKDF-SHA256 + AES-256-GCM columns and ML-KEM-1024 sealed embeddings
- **[Security Posture](security-posture.md)** — Security controls, compliance mode, and rate limits
- **[WebSocket RPC](WebSocket-RPC.md)** — Unified `/api/v1/events` WebSocket RPC transport contract
- **[Database](Database.md)** — Schema and Alembic migrations
- **[Model Management](Model-Management.md)** — Hardware detection, quantization, and model downloads
- **[OpenRouter Integration](OpenRouter-Integration.md)** — Thinking mode, tool use, streaming behavior, and compatibility rules
- **[Client-Side Caching](Client-Side-Caching.md)** — `localStorage` and IndexedDB caching layer (`SyncManager`, data flow, conflict resolution)
- **[Client Caching Storage Reference](Client-Caching-Storage-Reference.md)** — Hooks, IndexedDB tables, `localStorage` keys, and utilities

### UwUChat
- **[UwUChat Roadmap](uwuchat-roadmap.md)** — Owner-approved product direction, milestone evidence, and deferred companion goals
- **[Essential-Features Architecture](uwuchat-essential-features-architecture.md)** — Target architecture for closing `/chat` and authenticated parity gaps (Epic #14)
- **[Nostr & Capsize Identity Architecture](uwuchat-nostr-identity-architecture.md)** — Opt-in Capsize OIDC, NIP-07/NIP-98 Nostr identity, DEK separation, and `capsize-social` relay integration
- **[Prompt System](UwUChat-Prompt-System.md)** — Prompt assembly order, per-character vs global settings, and safety pipeline
- **[Complexity-Based Model Routing](Complexity-Based-Model-Routing.md)** — Dynamic model selection by prompt complexity
- **[Pricing Economics](UwUChat-Pricing-Economics.md)** — Token budgets, per-message cost analysis, and model pricing notes
- **[UwUChat Local Node](../projects/uwuchat/local_node/README.md)** — Offline-first SQLite node and local model setup
- **[UwUChat Desktop Companion](../projects/uwuchat/desktop_companion/README.md)** — Optional native Qt desktop client

### Extending & Contributing
- **[Extension Development](Extension-Development.md)** — Reference for building runtime extensions (replaces `Extensions.md` and `Plugins.md`)
- **[Filters](Filters.md)** — Image filters and effects
- **[Development](Development.md)** — Local development workflow
- **[Style Guide](Style-guide.md)** — Python code style and conventions
- **[Performance Optimizations](Performance-Optimizations.md)** — Speed and memory tuning
- **[Evaluation Testing](Evaluation-Testing-Strategy.md)** — LLM evaluation framework

---

## Links

- **[GitHub Repository](https://github.com/Capsize-Games/airunner-web)**
- **[Issue Tracker](https://github.com/Capsize-Games/airunner-web/issues)**
- **[Contributing Guide](../CONTRIBUTING.md)**
- **[Security Policy](../SECURITY.md)**
