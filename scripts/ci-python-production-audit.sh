#!/bin/sh
set -eu

: "${BUILD_ROOT:?container build root is required}"
profile_root="$BUILD_ROOT/slim-production"
mkdir -p "$profile_root"

# Private deploy-key checkouts are skipped by the workflow (with a
# ::warning::) when their secret is absent. Handle a missing source
# here by name instead of dying later in git/uv, and never claim the
# skipped profile was audited: airunner-common/capsize-commons are
# required by every profile, while capsize-fastmail/capsize-bluesky
# are additionally required by this slim production profile, so a
# missing optional source skips only this profile (the sibling
# full-ML audit still runs).
sources_dir=/src/.ci-sources
missing_required=
missing_optional=
for required in airunner-common capsize-commons; do
  if [ ! -d "$sources_dir/$required" ]; then
    case "$required" in
      airunner-common) origin="public pinned checkout" ;;
      capsize-commons) origin="secret EXT_DEPS_DEPLOY_KEY_COMMONS" ;;
    esac
    echo "::error::required source .ci-sources/$required is missing ($origin); slim production audit cannot run without it"
    missing_required=1
  fi
done
for optional in capsize-fastmail capsize-bluesky; do
  if [ ! -d "$sources_dir/$optional" ]; then
    case "$optional" in
      capsize-fastmail) secret_name=EXT_DEPS_DEPLOY_KEY_FASTMAIL ;;
      capsize-bluesky) secret_name=EXT_DEPS_DEPLOY_KEY_BLUESKY ;;
    esac
    echo "::warning::optional production source .ci-sources/$optional is missing (secret $secret_name unavailable); slim production profile was NOT audited"
    missing_optional=1
  fi
done
[ -z "$missing_required" ] || exit 1
if [ -n "$missing_optional" ]; then
  echo "::warning::skipping slim production audit; the sibling full-ML dependency audit still runs"
  exit 0
fi

# Reproduce the dependency profile used by extensions/docker/Dockerfile.prod:
# plain core install (no [server]/ML extras), then requirements-prod.txt.
cp -a /src/server "$profile_root/server"
cp -a /src/README.md "$profile_root/README.md"
cp -a /src/extensions/docker/requirements-prod.txt "$profile_root/requirements-prod.txt"
cp -a /src/.ci-sources "$profile_root/.ci-sources"

# Production references these two private integrations by Git URL. Use the
# same reviewed source commits checked out by the workflow, so the audit
# installs the exact package inputs without injecting SSH credentials into
# the disposable container.
python - "$profile_root/requirements-prod.txt" "$profile_root/.ci-sources" <<'PY'
from pathlib import Path
import sys

requirements = Path(sys.argv[1])
sources = Path(sys.argv[2])
text = requirements.read_text(encoding="utf-8")
replacements = {
    "capsize-fastmail @ git+https://github.com/Capsize-Games/capsize-fastmail.git@v0.1.0":
        f"capsize-fastmail @ { (sources / 'capsize-fastmail').as_uri() }",
    "capsize-bluesky @ git+https://github.com/Capsize-Games/capsize-bluesky.git@main":
        f"capsize-bluesky @ { (sources / 'capsize-bluesky').as_uri() }",
}
for old, new in replacements.items():
    if text.count(old) != 1:
        raise SystemExit(f"expected exactly one production source reference: {old.split()[0]}")
    text = text.replace(old, new)
requirements.write_text(text, encoding="utf-8")
PY

cd "$profile_root/server"

# Bootstrap the pinned installer used by the sibling full-ML audit.
python -m pip install --quiet --no-deps --target "$profile_root/uv-bootstrap" \
  "uv @ https://files.pythonhosted.org/packages/4b/a1/de02c0913726728eca56ee258875cbba9c7b0572c63f494fd9f55c7852e3/uv-0.13.4-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl#sha256=05e4332791b4d55b6dde8695b7fa6079b26991519f44760887c5dfbd5ca4fe53"
uv="$profile_root/uv-bootstrap/bin/uv"
"$uv" venv --python "$(command -v python)" --seed "$profile_root/.venv"
VIRTUAL_ENV="$profile_root/.venv"
PATH="$VIRTUAL_ENV/bin:$PATH"
export VIRTUAL_ENV PATH

"$uv" pip install --python "$VIRTUAL_ENV/bin/python" \
  "$profile_root/.ci-sources/airunner-common" \
  "$profile_root/.ci-sources/capsize-commons[http]" \
  "$profile_root/server" \
  -r "$profile_root/requirements-prod.txt" \
  pip-audit
pip check

# Match the Dockerfile's plain core install: no optional ML/native runtime
# packages should bring DiskCache into this production profile.
python - <<'PY'
from importlib import util
from importlib.metadata import PackageNotFoundError, distribution
from packaging.requirements import Requirement

requirements = distribution("airunner-engine").requires or []
if any(Requirement(req).name.lower() == "diskcache" for req in requirements):
    raise SystemExit("airunner-engine still requires diskcache")
required = (
    "fastapi",
    "uvicorn",
    "psycopg",
    "capsize-commons",
    "capsize-fastmail",
    "capsize-bluesky",
    "openai",
    "langgraph",
)
missing = []
for name in required:
    try:
        distribution(name)
    except PackageNotFoundError:
        missing.append(name)
if missing:
    raise SystemExit(f"incomplete slim production profile; missing: {', '.join(missing)}")
if distribution("capsize-commons").version != "0.1.6":
    raise SystemExit("reviewed capsize-commons source version is not installed")
try:
    distribution("diskcache")
except PackageNotFoundError:
    pass
else:
    raise SystemExit("diskcache is present in the slim production profile")
if util.find_spec("diskcache") is not None:
    raise SystemExit("diskcache module is importable in the slim production profile")
try:
    distribution("facehuggershield")
except PackageNotFoundError:
    pass
else:
    raise SystemExit("FacehuggerShield must remain quarantined")
print("diskcache absent from slim production metadata and environment")
PY

pip-audit --desc on
