# syntax=docker/dockerfile:1
# ---------------------------------------------------------------------------
# Pre-installed server dependency base image.
#
# Built and pushed to ghcr.io when server/package_metadata.py dependencies
# change.  Contains the heavy ML deps (torch, diffusers, transformers, etc.)
# plus the system packages (libgl, ffmpeg, etc.) the runtime needs.  The
# local docker/Dockerfile pulls this image as the base layer, then runs
# `pip install -e server[server]` to fill in the remaining lighter packages
# and swap in the CUDA llama-cpp-python wheel — no re-download of the
# multi-GB heavy packages.
#
#   docker build -f docker/deps.Dockerfile -t airunner-server-deps .
# ---------------------------------------------------------------------------

FROM python:3.13-slim-bookworm

# System libraries the runtime expects (Pillow, OpenCV, audio stacks).
RUN apt-get update && apt-get install -y --no-install-recommends \
        build-essential cmake git curl pkg-config ca-certificates \
        libgl1 libglib2.0-0 libsndfile1 ffmpeg \
    && sed -i '/^mozilla\/emSign_ECC_Root_CA_-_G3.crt$/s/^/!/; /^mozilla\/Comodo_AAA_Services_root.crt$/s/^/!/' /etc/ca-certificates.conf \
    && update-ca-certificates --fresh \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.4 /uv /usr/local/bin/uv

WORKDIR /app

# README.md is needed at install time — package_metadata.py reads it from
# the repo root to populate the package's long_description.
COPY README.md ./
COPY server ./server

# Install only the heavy ML deps that dominate disk usage (torch, diffusers,
# transformers, faster-whisper, sentence_transformers, …).  The remaining
# server[server] packages are lighter pure-Python / small-native libraries
# and get installed quickly in the final docker/Dockerfile build.
# Using --no-cache-dir because BuildKit cache mounts behave differently across
# buildx drivers; the image is rebuilt infrequently enough that warm-cache
# benefit is marginal.
RUN --mount=type=cache,target=/root/.cache/uv uv pip install --system "./server[server-deps]" pip==26.2.2 certifi==2026.10.19 'setuptools>=83.0.0'
