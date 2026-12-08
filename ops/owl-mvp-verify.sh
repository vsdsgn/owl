#!/bin/sh
# Reproducible isolated VPS verification; no production writes or API calls.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PYTHON=${OWL_PYTHON:-python3}
cd "$ROOT"
if [ -n "$(git status --porcelain)" ]; then
  printf '%s\n' 'WARNING: uncommitted changes in staging' >&2
fi
PYTHONDONTWRITEBYTECODE=1 "$PYTHON" -m unittest discover -s tests -q
PYTHONDONTWRITEBYTECODE=1 "$PYTHON" -m workledger.handoff_cli --help >/dev/null
if command -v node >/dev/null 2>&1; then
  FIXTURES=$(mktemp -d)
  trap 'rm -rf "$FIXTURES"' EXIT HUP INT TERM
  PYTHONPATH=. PYTHONDONTWRITEBYTECODE=1 "$PYTHON" interop/js/make_fixtures.py "$FIXTURES"
  OWL_JS_FIXTURE_DIR="$FIXTURES" node --test interop/js/test-consumer.mjs interop/js/test-producer.mjs interop/js/test-cli.mjs
fi
printf 'verified_commit=%s\n' "$(git rev-parse --short HEAD)"
