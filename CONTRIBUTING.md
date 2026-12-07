# AI Runner Web Contribution Guide

Thank you for your interest in contributing to `airunner-web`. This guide covers the repository workflow, coding conventions, and testing commands.

---

## Making Changes and Submitting Pull Requests

All development happens directly on `master`. The project does not maintain a separate long-lived development branch.

- **Maintainers** commit directly to `master` without feature branches or pull requests.
- **Contributors** fork [Capsize-Games/airunner-web](https://github.com/Capsize-Games/airunner-web), create a branch, and open a pull request targeting `master`. Use a branch name in the form `[feature/bug/patch]/issue_number-description`.

Example:

```bash
git checkout master
git pull
git checkout -b bug/321-some-broken-feature-fix
```

Make your changes, commit them, push your branch, and open a pull request targeting `master`.

### Pull Request Requirements

- Provide a clear title and description explaining the change.
- Target `master` as the base branch.
- Address review feedback.
- Ensure tests and linters pass before merge.

---

## Reporting Bugs and Requesting Features

Track bugs, feature requests, and language support requests on the GitHub issue tracker using the [issue templates](https://github.com/Capsize-Games/airunner-web/issues/new/choose):

- [Bug report](https://github.com/Capsize-Games/airunner-web/issues/new?template=bug_report.md)
- [Feature request](https://github.com/Capsize-Games/airunner-web/issues/new?template=feature_request.md)
- [Language support](https://github.com/Capsize-Games/airunner-web/issues/new?template=language_support.md)

The organization also tracks planning on its [project board](https://github.com/orgs/Capsize-Games/projects/23).

## Reporting Security Vulnerabilities

**Do not open a public issue for a suspected vulnerability.** Report security issues privately via GitHub private vulnerability reporting (Security tab) or by emailing **security@uwuchat.com**.

See [SECURITY.md](SECURITY.md) for the full policy, what to include, response timelines (initial acknowledgment within 48 hours, status update within 5 business days), and coordinated disclosure.

---

## Coding Conventions

Python code follows [PEP 8](https://pep8.org/) and the project [Style Guide](wiki/Style-guide.md).

### Key Style Rules

- **Line length:** Limit lines to 79 characters.
- **Indentation:** Use 4 spaces per indentation level, never tabs.
- **Naming conventions:**
  - Variables and functions: `snake_case`
  - Classes: `PascalCase`
  - Constants: `UPPERCASE_WITH_UNDERSCORES`
- **Imports:**
  - Group imports into standard library, third-party, and local imports, separated by blank lines.
  - Prefer absolute imports.
- **Comments and docstrings:**
  - Use Google-style docstrings for modules, classes, and functions.
  - Keep inline comments minimal and relevant.
- **Formatting and linting:**
  - Use [black](https://pypi.org/project/black/) for formatting and [ruff](https://docs.astral.sh/ruff/) for linting (both configured in `pyproject.toml`).

### Logging Practices

- Use `self.logger` inside classes:
  - `self.logger.debug("...")`
  - `self.logger.info("...")`
  - `self.logger.warning("...")`
  - `self.logger.error("...")`
- Never log prompts, conversation bodies, tokens, secrets, or user content. Log counts, IDs, hashes, and state transitions only.

---

## Repository Architecture

`airunner-web` separates the shared framework from product overlays and runtime extensions:

- **`server/`**: FastAPI backend (`airunner-engine`) that orchestrates LLM, STT, TTS, and image generation workloads. Runs as `airunner-server` (default port 8080) or `airunner-daemon` (default port 8188).
- **`server/src/airunner_engine/runtimes/contracts/`**: Shared transport contracts between services and clients.
- **`client/`**: React/TypeScript web GUI (`@airunner/client`) built with Vite.
- **`projects/uwuchat/` and `projects/uwuchat_hosted/`**: UwUChat product code built on the framework. Keep product-specific behavior under `projects/`, not inside `client/src/` or `server/src/airunner_engine/`.
- **`extensions/`**: Convention-based runtime extensions (`auth`, `conversation_inspector`, `object_storage`, `persona`, `social`, `uwu_creator`).

### Development Workflow

**Docker (default development stack):**

See [docker/README.md](docker/README.md) to run PostgreSQL, Redis, Celery, the API server (`http://localhost:8080`), and the Vite client (`http://localhost:5173`) in containers.

**Local host environment (Python 3.13.3+ in `./venv` and Node.js 22+):**

1. Start the daemon on port 8188:
   ```bash
   ./scripts/dev/run_services.sh
   ```

2. Start the web client in a separate terminal:
   ```bash
   cd client
   npm install
   npm run dev
   ```

3. Open `http://localhost:5173` in your browser.

Or use the combined launcher:

```bash
./scripts/run_web.sh
```

---

## Web Client Development

The web client is a React/TypeScript application in `client/`:

- Built with [React](https://react.dev/), [TypeScript](https://www.typescriptlang.org/), and [Vite](https://vitejs.dev/)
- Communicates with the backend over REST and WebSocket endpoints under `/api/v1/*`
- Source files live under `client/src/`

### Building and Running

```bash
cd client
npm install
npm run dev       # Dev server on http://localhost:5173 (proxies /api/v1 to http://127.0.0.1:8188 by default)
npm run build     # Typecheck and production build to client/dist/
npm run lint      # ESLint
npm test          # Vitest unit tests
```

Set `VITE_API_PROXY_TARGET` if your backend runs on another address (for example `http://localhost:8080` when targeting `airunner-server`). Set `AIRUNNER_PROJECT=uwuchat` to build or run the UwUChat client shell.

---

## Testing

Test suites live under `server/tests/`, `server/src/airunner_engine/tests/`, `extensions/*/tests/`, `projects/uwuchat/server/tests/`, and `client/src/`.

### Backend Tests

Inside Docker:

```bash
docker compose exec server python -m pytest server/tests
docker compose exec server python -m pytest server/tests/test_service_bootstrap.py -v
```

From a local virtualenv with `server[development]` installed:

```bash
# Unit suite
./venv/bin/python -m pytest
./venv/bin/python scripts/run_tests.py --unit

# Service bootstrap and runtime smoke checks
./venv/bin/python -m pytest server/tests/test_service_bootstrap.py -v
./venv/bin/python scripts/run_tests.py --llm-runtime-smoke
./venv/bin/python scripts/run_tests.py --stt-runtime-smoke
./venv/bin/python scripts/run_tests.py --art-runtime-smoke
./venv/bin/python scripts/run_tests.py --tts-runtime-smoke
```

### Frontend Tests

```bash
cd client
npm test
```

### CI Checks

GitHub Actions workflows in `.github/workflows/` run Semgrep and Bandit (`security-scan.yml`), Gitleaks (`secret-scan.yml`), and `pip-audit`/`npm audit` (`dependency-scan.yml`) on pushes and pull requests to `master`.

Write tests for new features and bug fixes following the structure of existing tests.

---

## Documentation Contributions

- Subsystem and architectural documentation lives in [wiki/](wiki/Home.md), with `README.md` files in `client/`, `server/`, `docker/`, `extensions/`, and `projects/`.
- Update relevant documentation when changing behavior, configuration, or scripts.
- Keep prose direct, accurate, and grounded in the code.

---

## Commit Message Standards

- If you have the pre-commit hook installed, do not bypass it with `--no-verify`.
- Write descriptive commit messages that explain why the change is needed.
- Follow this format:
  ```text
  type: Short description

  Detailed explanation of the change (if necessary).
  ```
- Example:
  ```text
  feat: Add support for Z-Image generation

  Add support for Z-Image models in the image generation pipeline.
  ```
