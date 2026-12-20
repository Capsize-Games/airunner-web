#!/bin/sh
set -eu

: "${BUILD_ROOT:?container build root is required}"
profile_root="$BUILD_ROOT/full-ml"
mkdir -p "$profile_root"

# This profile installs airunner-common and capsize-commons from
# .ci-sources and does not use capsize-fastmail/capsize-bluesky, so a
# missing fastmail/bluesky deploy key does not affect it. A missing
# required source (skipped private checkout) must fail by name here
# rather than surfacing later as an opaque resolver/git error.
sources_dir=/src/.ci-sources
for required in airunner-common capsize-commons; do
  if [ ! -d "$sources_dir/$required" ]; then
    case "$required" in
      airunner-common) origin="public pinned checkout; slim production audit also requires it" ;;
      capsize-commons) origin="secret EXT_DEPS_DEPLOY_KEY_COMMONS; slim production audit also requires it" ;;
    esac
    echo "::error::required source .ci-sources/$required is missing ($origin); full-ML dependency audit was NOT performed"
    exit 1
  fi
done

# package_metadata.py reads the repository README from its parent.
cp -a /src/server "$profile_root/server"
cp -a /src/README.md "$profile_root/README.md"
cp -a /src/.ci-sources "$profile_root/.ci-sources"
cd "$profile_root/server"

# Bootstrap uv using the Python image's existing pip.
python -m pip install --quiet --no-deps --target "$profile_root/uv-bootstrap" \
  "uv @ https://files.pythonhosted.org/packages/4b/a1/de02c0913726728eca56ee258875cbba9c7b0572c63f494fd9f55c7852e3/uv-0.13.4-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl#sha256=05e4332791b4d55b6dde8695b7fa6079b26991519f44760887c5dfbd5ca4fe53"
uv="$profile_root/uv-bootstrap/bin/uv"
"$uv" venv --python "$(command -v python)" --seed "$profile_root/.venv"
VIRTUAL_ENV="$profile_root/.venv"
PATH="$VIRTUAL_ENV/bin:$PATH"
export VIRTUAL_ENV PATH
"$uv" pip install --python "$profile_root/.venv/bin/python" \
  "$profile_root/.ci-sources/airunner-common" \
  "$profile_root/.ci-sources/capsize-commons[http]" \
  -e ".[server]" pip-audit

# The ML/server extra still brings diskcache through llama-cpp-python. Keep
# the regression assertion scoped to airunner-engine's own metadata; the
# separately audited slim production profile must contain no diskcache.
python - <<PY
from importlib.metadata import distribution
from packaging.requirements import Requirement
requirements = distribution("airunner-engine").requires or []
if any(Requirement(req).name.lower() == "diskcache" for req in requirements):
    raise SystemExit("airunner-engine still requires diskcache")
print("diskcache absent from airunner-engine requirements")
if distribution("capsize-commons").version != "0.1.6":
    raise SystemExit("reviewed capsize-commons source version is not installed")
PY

# Refuse an empty or incomplete installation that would make the audit pass.
count=$(pip list --format=freeze | wc -l)
echo "packages installed: ${count}"
if [ "${count}" -lt 100 ]; then
  echo "::error::only ${count} packages installed; environment is incomplete"
  exit 1
fi

# PYSEC-2026-2447 is the one existing accepted exception for the optional ML
# profile: llama-cpp-python still requires diskcache 5.6.3, which has no
# fixed release. The production profile is audited separately without any
# ignored findings and does not install this optional ML dependency.
pip-audit --desc on --ignore-vuln PYSEC-2026-2447
