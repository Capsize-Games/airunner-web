# Docker Local Development

This is the local **development** stack for `airunner-web`: PostgreSQL (`pgvector`), Redis, Celery workers, the AI Runner FastAPI server, and an opt-in Vite dev server, with the local ML stack available so GPU features run in Docker like bare-metal. Production deployment topology and secrets live outside this repository.

## Prerequisites

- Docker Engine and Compose v2 (`docker compose version`)
- For GPU passthrough: an NVIDIA driver and [nvidia-container-toolkit](https://github.com/NVIDIA/nvidia-container-toolkit). No CUDA base image is required on the host because PyTorch's Linux wheels bundle the CUDA runtime.

## Quickstart

`docker/Dockerfile` defaults to pulling pre-built base images (`server-deps:py3.13` and `llama-cuda-builder:v0.3.26-2`) from `BASE_IMAGE_REPO` (`ghcr.io/capsize-games/airunnerweb`, private GHCR packages). If you have `read:packages` access, log in with `docker login ghcr.io` before building. When building from a standalone checkout without access to those base images, set `BUILD_DEPS_LOCAL=1` (and `LLAMA_WHEEL_SOURCE=local` if building with CUDA), or override `BASE_IMAGE_REPO` to point at your own registry.

`scripts/docker.sh` also enables the external HeadlessCode sidecar compose override by default (`CODE_HARNESS=1`). Because that sidecar compose file is not bundled in this repository, pass `AIRUNNER_CODE_HARNESS=0` for a standalone checkout:

```bash
# First-time local image build (skip private GHCR base images)
BUILD_DEPS_LOCAL=1 AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh build server

# Start the dev stack (auto-detects NVIDIA GPU)
AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh up

# Also start the Vite dev server (http://localhost:5173)
AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh up --client

# Follow server logs
AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh logs server
```

First run prompts for a missing `OPENROUTER_API_KEY`, generates `AIRUNNER_JWT_SECRET`, and saves them to `projects/uwuchat/.env`.

The API listens on `http://localhost:8080` (bound to `127.0.0.1` by default). Source directories (`./server`, `./extensions`, `./projects`, and `./client` in the client container) are bind-mounted for live edits. Set `AIRUNNER_DEV_RELOAD=1` to have the server restart automatically on Python source changes.

### Default Dev Accounts

On an empty database, the initial migration seeds two local accounts when `AIRUNNER_ALLOW_DEV_SEED` is truthy:

- `admin@example.com` / `admin123` (superuser)
- `user@example.com` / `user1234`

`docker-compose.yml` defaults `AIRUNNER_ALLOW_DEV_SEED` to `1`. Set `AIRUNNER_ALLOW_DEV_SEED=0` to boot with no seeded accounts. Any deployment that does not set this flag gets no seeded accounts.

### Running the Tests

`docker-compose.yml` mounts `./server`, `./extensions`, and `./projects` into `/app` (it does not mount `./scripts`), so run `pytest` directly inside the `server` container:

```bash
docker compose exec server python -m pytest server/tests
```

Database-backed tests (including the UwUChat `_db` fixture) require `AIRUNNER_TEST_DATABASE_URL`, and it must name a **different** database from `AIRUNNER_DATABASE_URL`. Because the fixture runs migrations and writes test data, pointing it at the application database is rejected. Without `AIRUNNER_TEST_DATABASE_URL`, database-backed tests skip.

Create the test database once, then pass the URL when running tests:

```bash
docker compose exec db psql -U airunner -d airunner \
  -c "CREATE DATABASE airunner_test"
docker compose exec -e AIRUNNER_TEST_DATABASE_URL=postgresql+psycopg://airunner:airunner@db:5432/airunner_test \
  server python -m pytest server/tests
```

## What Runs

| Service | Image / Build | Purpose |
|---|---|---|
| `db` | `pgvector/pgvector:pg16` | Multi-tenant PostgreSQL 16 database (per-user schemas + `pgvector`) |
| `airunner-redis` | `redis:7.2-alpine` | Internal Redis broker and cache |
| `server` | `docker/Dockerfile` | FastAPI API server (`airunner-server`, port 8080) |
| `celery` | `docker/Dockerfile` | Celery worker (`default`, `downloads` queues) |
| `celery-sync` | `docker/Dockerfile` | Celery worker (`sync` queue) |
| `celery-beat` | `docker/Dockerfile` | Celery Beat periodic task scheduler |
| `capsize-persona` | `${CAPSIZE_PERSONA_PATH:-../capsize-persona}` | Sibling persona service (requires sibling repo checkout) |
| `capsize-social` | `${CAPSIZE_SOCIAL_PATH:-../capsize-social}` | Sibling social service (requires sibling repo checkout) |
| `client` | `node:22-bookworm-slim` (`client` profile) | Vite dev server (port 5173) |

If `../capsize-persona` and `../capsize-social` are not checked out beside this repository, start specific services (for example `docker compose --env-file projects/uwuchat/.env up -d db airunner-redis server`) instead of starting every service in `docker-compose.yml`.

## GPU

`./scripts/docker.sh` adds `docker-compose.gpu.yml` automatically when an NVIDIA GPU is present **and** Docker can reach it. To control this manually:

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up   # force GPU
AIRUNNER_NO_GPU=1 AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh up   # force CPU
```

GPU passthrough requires two host components, and `scripts/docker.sh` checks both:

1. **NVIDIA driver loaded.** Detected via `nvidia-smi`, `/dev/nvidia0`, or `/proc/driver/nvidia/version`.
2. **`nvidia-container-toolkit` installed and registered with Docker.** Without it, the wrapper prints a warning and falls back to CPU (otherwise Compose fails with *"could not select device driver nvidia"*).

Install the toolkit once on a Debian/Ubuntu host:

```bash
curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
  | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
  | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#' \
  | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
sudo apt-get update && sudo apt-get install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
```

Restart Docker (systemd or sysvinit):

```bash
sudo systemctl restart docker
# or:
sudo service docker restart
```

Verify Docker exposes the NVIDIA runtime, then start the stack:

```bash
docker info | grep -i nvidia          # expect: Runtimes: ... nvidia ...
docker run --rm --gpus all nvidia/cuda:12.4.0-base-ubuntu22.04 nvidia-smi
AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh up
```

When the GPU is active, `HardwareProfiler` reports a non-zero `total_vram_gb` and the edge footer displays hardware stats.

### GGUF LLM on GPU

PyTorch workloads (Diffusers, embeddings, TTS) use the GPU once passthrough works, while `llama-cpp-python` must be built with CUDA (the default PyPI wheel is CPU-only). When `docker-compose.gpu.yml` is active, it passes `AIRUNNER_LLAMA_CUDA=1` and `AIRUNNER_GGUF_N_GPU_LAYERS=-1`.

By default, `docker-compose.gpu.yml` pulls a pre-built CUDA wheel (`LLAMA_WHEEL_SOURCE=1`) from `BASE_IMAGE_REPO` (`ghcr.io/capsize-games/airunnerweb`). To compile `llama-cpp-python` from source locally (Ada/Hopper/Blackwell CUDA architectures `89;90;120`), build with:

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml build \
  --build-arg BUILD_DEPS_LOCAL=1 \
  --build-arg LLAMA_WHEEL_SOURCE=local \
  server
```

Verify GPU offload inside the container:

```bash
docker compose exec server python -c "import llama_cpp; print(llama_cpp.llama_supports_gpu_offload())"
```

For a lighter, API-only image without PyTorch or Diffusers, build with `AIRUNNER_DOCKER_EXTRAS=core`.

## Model Data and Persistence

The application's `AIRUNNER_BASE_PATH` (models, art output, runtime config, caches) lives at `/data` in the container. By default it uses a Docker named volume (`airunner_data`):

```bash
docker volume ls | grep airunner_data   # find the project-prefixed volume name
docker compose down                     # keeps volumes and downloaded models
docker compose down -v                  # destroys volumes (database, models, runtime state)
```

A fresh named volume is empty, so the first local LLM or art request downloads models. To reuse models already on the host and keep model files outside Docker volumes, set `AIRUNNER_DATA_DIR` in `projects/uwuchat/.env`:

```bash
# projects/uwuchat/.env
AIRUNNER_DATA_DIR=/home/youruser/.local/share/airunner
```

That bind-mounts your host directory at `/data`. Bind mounts are never removed by `docker compose down -v`.

Caveats:

- The container runs as `root`, so models downloaded by the container into a host bind mount are root-owned. Reading existing user-owned models is unaffected.
- The Hugging Face cache is bind-mounted separately at `/data/huggingface` from `${HF_HOME:-~/.cache/huggingface}` so downloads share the host cache.

## Extensions and Build Boundary

`docker/Dockerfile` copies only `server/` (`COPY server ./server`) and never bakes `extensions/` into the development image. Instead, `docker-compose.yml` bind-mounts `./extensions:/app/extensions` at runtime, and active extensions are enabled via `AIRUNNER_EXTENSIONS` in `projects/uwuchat/.env`.

If `/app/extensions/docker/requirements-prod.txt` is present and `AIRUNNER_EXTENSIONS` is set, `docker/entrypoint.sh` installs extension dependencies into the `airunner_ext_deps` volume (`/opt/ext-deps`) when the requirements hash changes.

## Common Tasks

```bash
AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh migrate     # apply migrations (core + extensions)
AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh shell       # open bash in the server container
AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh psql        # open psql against the database
AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh recreate server  # recreate server and dependent workers after .env changes
AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh auth list   # run auth extension CLI commands
AIRUNNER_CODE_HARNESS=0 ./scripts/docker.sh down        # stop containers (volumes persist)
docker compose down -v                                  # stop containers and remove named volumes
```

## Notes

- `docker/entrypoint.sh` waits for PostgreSQL and runs Alembic migrations automatically on container startup.
- `AIRUNNER_REQUIRE_POSTGRES=1` is set in `docker-compose.yml`, so the container server refuses to fall back to SQLite.
- `docker-compose.yml` mounts `~/.config/airunner-gitconfig:/root/.gitconfig:ro` into `server` for private extension git dependencies when present on the host.
