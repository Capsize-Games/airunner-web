# Development

This guide covers setting up and contributing to the AI Runner project.

## Project Structure

```
airunner/
├── client/                    # React + Vite frontend
│   ├── src/
│   │   ├── api/              # HTTP/WebSocket API clients
│   │   ├── components/       # UI components
│   │   ├── features/         # Feature modules (art, canvas)
│   │   └── styles/           # SCSS styles
│   └── package.json
├── server/                    # Python backend
│   └── src/airunner_engine/
│       ├── api/              # FastAPI server
│       ├── art/              # Image generation pipelines
│       ├── bootstrap/        # Initial data setup
│       ├── config/           # Runtime configuration
│       ├── conversations/    # Chat history
│       ├── database/         # SQLAlchemy + Alembic
│       ├── documents/        # ZIM file scanning
│       ├── downloads/        # Model download system
│       ├── eval/             # LLM evaluation framework
│       ├── ipc/              # Inter-process communication
│       ├── llm/              # LLM orchestration
│       ├── model_management/ # Hardware-aware model loading
│       ├── runtimes/         # Runtime executors and launchers
│       ├── tools/            # LLM tool calling (web search, etc.)
│       └── workers/          # Background workers
├── electron/                  # Desktop Electron wrapper
├── packaging/                 # Linux packaging (AppImage, .deb)
└── scripts/                   # Build and dev scripts
```

## Setting Up the Environment

1. **Clone the repository:**
   ```bash
   git clone https://github.com/<your-org>/<repo>.git
   cd airunner
   ```

2. **Run the install script:**
   ```bash
   ./scripts/install.sh
   ```

3. **Run in development mode:**
   ```bash
   ./scripts/run_web.sh
   ```

### Frontend Development (Hot Reload)

The frontend dev server runs on port 5173 with hot module replacement:

```bash
cd client
npm run dev
```

### Backend Development

Run the backend API server separately:

```bash
cd server
uvicorn airunner_engine.api.server:app --reload --port 8080
```

## Environment Variables

Key environment variables for development:

| Variable | Default | Description |
|----------|---------|-------------|
| `AIRUNNER_BASE_PATH` | `~/.local/share/airunner` | Persistent data directory |
| `AIRUNNER_DB_URL` | SQLite path | Database connection string |
| `AIRUNNER_LOG_LEVEL` | `INFO` | Logging verbosity |
| `AIRUNNER_LLM_ON` | `1` | Enable/disable LLM |
| `AIRUNNER_DAEMON` | `0` | Run in daemon mode |
| `AIRUNNER_NO_PRELOAD` | `0` | Skip model preloading |
| `AIRUNNER_DEFAULT_LLM_HF_PATH` | HF path | Default LLM model |
| `PYTORCH_CUDA_ALLOC_CONF` | Config | PyTorch memory config |

## Testing

### Running Tests

```bash
# Run all tests
airunner-tests

# Or directly with pytest
pytest server/src/

# With coverage
airunner-test-coverage-report

# Run eval tests
pytest server/src/ -m eval
```

### Canonical baseline runs (headless worker rounds)

Any task that reports before/after test baselines (module splits,
refactors, coverage work) must use these two commands and paste the
REAL output in the closing report — a report's numbers are claims, not
evidence, until reproduced:

```bash
docker compose exec server bash -c 'cd /app && python -m pytest server/tests -q --ignore=server/tests/test_stt_transcribe_functional.py'
docker compose exec server bash -c 'cd /app && python -m pytest server/src/airunner_services/tests -q'
```

#### FHE/tenseal environment note — read before trusting any baseline

The `server/tests/test_fhe_*.py` suite exercises the CKKS homomorphic
encryption helpers (`server/src/airunner_services/utils/crypto/fhe_helpers.py`),
which import `tenseal` lazily. In a dev container **without** a working
FHE runtime those tests fail at setup with TenSEAL import errors,
inflating the baseline by ~22 FAILED/ERROR lines. This is a real
incident: issue #27's "14 failed / 1161 passed / 30 errors" baseline was
an artifact of the broken runtime and cost a full review round to
correct — the clean baseline was "12 failed / 1183 passed / 10 errors",
byte-for-byte identical to master.

**Before trusting baseline counts, verify the FHE runtime:**

```bash
docker compose exec server python -c "import tenseal; print(tenseal.__version__)"
```

Expected on the current server image: `0.3.16`. If that import fails:

1. The baseline is contaminated — fix or exclude the FHE suite, don't
   record the inflated numbers as the baseline.
2. The FHE-dependent set is `server/tests/test_fhe_*.py` (six files:
   `test_fhe_knowledge_search.py`, `test_fhe_cross_account_isolation.py`,
   `test_fhe_public_context_scoping.py`, `test_fhe_shared_scoring.py`,
   `test_fhe_model_columns.py`, `test_fhe_privacy_hardening_round2.py`;
   `test_fhe_startup_check.py` mocks a missing tenseal and passes either
   way).
3. The expected CLEAN baseline for `server/tests` is **12 failed /
   ~1183-1187 passed / 10 errors** — every remaining failure/error is
   pre-existing on master (eval scale tests, pgvector functional tests,
   art-daemon WS tests, orchestration-tools tests). A baseline that
   differs from this shape by more than a few tests deserves
   investigation, not a shrug.

### Test Markers

| Marker | Description |
|--------|-------------|
| `gui` | Tests requiring Qt GUI (legacy) |
| `fast` | Fast tests with mocked responses |
| `slow` | Tests that take longer |
| `eval` | LLM quality evaluation tests |
| `gpu` | Tests requiring GPU hardware |
| `asyncio` | Async test support |

### Writing Tests

- Unit tests live alongside their component in a `tests/` directory
- Eval tests live in `server/src/airunner_engine/eval/tests/`
- Name test files `test_<module_name>.py`
- Mock external dependencies (APIs, databases) for unit tests
- Use `@pytest.mark.eval` for LLM quality tests

## Code Style

- **PEP 8** — Follow Python style guide
- **Line length**: 79 characters
- **Black** formatter configured in `pyproject.toml`
- **Type hints** required for all functions and methods
- **Docstrings** for all public classes and functions

Run quality checks:
```bash
# Code quality report
airunner-quality-report

# Remove unused imports
airunner-remove-unused-imports
```

## Database Migrations

AI Runner uses Alembic for database migrations:

```bash
# Generate a new migration
airunner-generate-migration "Description of changes"

# Apply pending migrations
airunner-migrate
```

Migrations are located in `server/src/airunner_engine/database/alembic/versions/`.

## Building for Distribution

### Desktop Bundle

```bash
# Linux AppImage
./scripts/package_linux_appimage.sh

# Windows (PowerShell)
./scripts/package_windows_nsis.ps1
```

### Docker Image

```bash
docker build -t airunner .
```

## Documentation

- **ALL documentation** goes in this wiki repository (`airunner.wiki`)
- Component-level `README.md` files are acceptable for internal developer docs
- Never create `.md` files in the main repository's `docs/` folder (it is git-ignored)

## API Service Layer

The backend exposes a FastAPI REST API. See the [API README](https://github.com/<your-org>/<repo>/blob/develop/server/README.md) for available endpoints.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Write/update tests
5. Ensure all tests pass
6. Submit a pull request

See [CONTRIBUTING.md](https://github.com/<your-org>/<repo>/blob/develop/CONTRIBUTING.md) for details.
