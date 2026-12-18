#!/usr/bin/env bash
set -Eeuo pipefail

if [[ $# -lt 2 || -z ${CI_CACHE:-} || $CI_CACHE != /* ]]; then
  echo 'usage: CI_CACHE=/absolute/data/path ci-audit-container.sh IMAGE COMMAND...' >&2
  exit 2
fi
mkdir -p "$CI_CACHE/scratch" "$CI_CACHE/pip-cache" "$CI_CACHE/uv-cache" "$CI_CACHE/npm-cache"
# The private repo's original wrapper refused a CI_CACHE on the system
# disk to protect the workstation's nearly-full root filesystem.
# GitHub-hosted runners are ephemeral single-disk VMs that are
# discarded after the job, so that refusal does not apply here; the
# scratch cleanup below still bounds what the audit leaves behind.
audit_scratch=$(mktemp -d "$CI_CACHE/scratch/audit-XXXXXXXX")
audit_name="airunner-$(basename "$audit_scratch")"
container_scratch="/ci/scratch/$(basename "$audit_scratch")"

cleanup() {
  local audit_status=$?
  trap - EXIT
  if ! docker info --format '{{.ID}}' >/dev/null 2>&1; then
    echo "Docker state unavailable; retaining audit scratch: $audit_scratch" >&2
    exit 1
  fi
  if docker container inspect "$audit_name" >/dev/null 2>&1; then
    docker rm --force "$audit_name" >/dev/null || exit 1
  fi
  rm -rf -- "$audit_scratch"
  exit "$audit_status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' HUP TERM
mkdir -p "$audit_scratch/home" "$audit_scratch/tmp"
docker run --rm --name "$audit_name" --user "$(id -u):$(id -g)" \
  --mount "type=bind,src=$PWD,dst=/src,readonly" \
  --mount "type=bind,src=$CI_CACHE,dst=/ci" \
  --workdir "$container_scratch" \
  -e BUILD_ROOT="$container_scratch" -e HOME="$container_scratch/home" \
  -e TMPDIR="$container_scratch/tmp" -e PIP_CACHE_DIR=/ci/pip-cache \
  -e UV_CACHE_DIR=/ci/uv-cache -e UV_LINK_MODE=hardlink \
  -e UV_PYTHON_DOWNLOADS=never -e npm_config_cache=/ci/npm-cache \
  "$@"
