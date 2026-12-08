#!/bin/sh
# run_matrix.sh -- full parity run: smoke + gates + copy check.
# Fails (exit 1) when any matrix row fails or any gate/check fails.
set -eu
cd "$(dirname "$0")"
echo "== live smoke =="
node live_smoke.mjs
smoke=$?
echo "== gates =="
node check_gates.mjs
gates=$?
echo "== public copy =="
node check_public_copy.mjs
copy=$?
echo "smoke=$smoke gates=$gates copy=$copy"
[ "$smoke" -eq 0 ] && [ "$gates" -eq 0 ] && [ "$copy" -eq 0 ]
