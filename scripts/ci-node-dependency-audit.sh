#!/bin/sh
set -eu

: "${BUILD_ROOT:?container build root is required}"
cp -a /src/client/. "$BUILD_ROOT/"
cd "$BUILD_ROOT"
npm ci --silent
npm audit --audit-level=high
