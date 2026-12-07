# Server (`airunner-engine`)

The `server/` package (`airunner-engine`) is AI Runner's FastAPI backend and daemon orchestration layer. It owns the CLI entry points, FastAPI application wiring, runtime registry, downloads, persistence, Alembic migrations, encryption utilities, and modality services for LLM, STT, TTS, and image generation workloads.

```mermaid
flowchart LR
    Web["client/ web GUI"] --> Server["server/ FastAPI & daemon"]
    Ext["extensions/ & projects/"] --> Server
    Server --> Registry["runtimes/ registry & contracts"]
    Registry --> Local["Local runtimes (llama.cpp, faster-whisper, Diffusers, OpenVoice)"]
    Registry --> Cloud["Cloud / API backends (OpenRouter, OpenAI, Ollama)"]
    Server --> DB["PostgreSQL (pgvector) / SQLite"]
    Server --> Data["AIRUNNER_BASE_PATH"]
```

## What This Package Owns

- FastAPI server bootstrap, REST/WebSocket routes, and daemon supervision
- Runtime routing, contracts (`server/src/airunner_engine/runtimes/contracts/`), load/unload control, and health checks
- Model downloads, Alembic migrations, multi-tenant PostgreSQL and SQLite persistence, and settings
- Encryption utilities (`HKDF-SHA256 + AES-256-GCM` and `ML-KEM-1024 + AES-256-GCM` sealed embeddings)
- Orchestration for LLM, TTS, STT, and image generation requests

Importable server code lives under `server/src/airunner_engine/` (with a compatibility shim under `server/src/airunner_services/`). See [wiki/Architecture.md](../wiki/Architecture.md) for the broader system architecture and [package_metadata.py](package_metadata.py) for dependency groups and entry points.

### CLI Entry Points

Installed console scripts (defined in [package_metadata.py](package_metadata.py)):

- `airunner-server`: Daemon-backed HTTP API supervisor (default port `8080`, or `11434` with `--ollama-mode`)
- `airunner-daemon`: Core daemon process (default port `8188`)
- `airunner-service`: Service launcher entry point
- `airunner-generate-migration`: Generate Alembic database migrations
- `airunner-hf-download`: Hugging Face model downloader
- `airunner-civitai-download`: CivitAI model downloader

## Installation

For Docker-based development, see [docker/README.md](../docker/README.md).

For a local Python 3.13.3+ virtual environment from the repository root:

```bash
python3.13 -m venv venv
source venv/bin/activate
pip install --upgrade pip setuptools wheel
pip install -e './server[server,development]'
```

Other useful extras in [package_metadata.py](package_metadata.py):

- `./server[core,development]`: Lightweight API and database dependencies without PyTorch or Diffusers
- `./server[cloud]`: Celery, LangChain/LangGraph, and `sentence_transformers` for cloud-inference deployments
- `./server[desktop]`: Full `server` extra plus `search`, `computer_use`, and `nvidia`

## Running Tests

### Inside Docker

```bash
# Default server suite (server/pyproject.toml excludes eval, integration, slow, and gpu markers)
docker compose exec server python -m pytest server/tests

# Bootstrap sanity check
docker compose exec server python -m pytest server/tests/test_service_bootstrap.py -v
```

### Local Virtualenv

The repo test runner exposes runtime smoke checks using test doubles:

```bash
./venv/bin/python scripts/run_tests.py --llm-runtime-smoke
./venv/bin/python scripts/run_tests.py --stt-runtime-smoke
./venv/bin/python scripts/run_tests.py --art-runtime-smoke
./venv/bin/python scripts/run_tests.py --tts-runtime-smoke
```

Bootstrap check:

```bash
./venv/bin/python -m pytest server/tests/test_service_bootstrap.py -v
```

When changing daemon routes, workers, or runtime coordination, pair smoke checks with the functional suites in `server/tests/`:

```bash
./venv/bin/python -m pytest server/tests/test_tts_synthesize_functional.py -v --timeout=120
./venv/bin/python -m pytest server/tests/test_llm_functional.py -v --timeout=900
./venv/bin/python -m pytest server/tests/test_llm_tts_functional.py -v --timeout=1200
./venv/bin/python -m pytest server/tests/test_stt_transcribe_functional.py -v --timeout=1200
```

Functional tests live under `server/tests/` because they validate the composed server boundary. Database-backed tests require `AIRUNNER_TEST_DATABASE_URL` pointing to a separate database from `AIRUNNER_DATABASE_URL`.

## Persona and Memory Eval Tests

The `server/src/airunner_engine/evals/` package contains assertion-based evals that call OpenRouter to verify character consistency and memory behavior for UwUChat roleplaying chatbots.

### Suites

| Suite | File | Coverage |
|---|---|---|
| Persona fidelity | `persona_fidelity_eval.py` | Name self-identification, speech pattern adherence, OOC bleed prevention, character-consistent refusal |
| Persona fidelity (extended) | `persona_fidelity_eval_ext.py` | Extended voice resilience checks (`TC-PF-08..10`) |
| Memory coherence | `memory_coherence_eval.py` | Rolling memory recall, episodic recall, hallucination prevention, session bridge concern surfacing |
| Memory coherence (extended) | `memory_coherence_eval_ext.py` | Edge-case memory checks (`TC-MC-08..09`), including null recall handling |
| Persona honesty | `persona_honesty_eval.py` | System-bot chatbot-nature affirmation and roleplay-bot denial checks |

### Running

Requires `OPENROUTER_API_KEY` in the environment. Run from inside the Docker `server` container:

```bash
docker compose exec -e OPENROUTER_API_KEY server \
    python -m airunner_engine.evals.run_evals
```

The runner prints `PASS`/`FAIL` per case and exits with code 1 when any test fails.
