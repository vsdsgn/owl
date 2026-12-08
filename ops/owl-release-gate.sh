#!/bin/sh
# Release safety regression suite. Must pass before an end-user release.
# Intentionally kept separate from development CI while blockers remain open.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PYTHON=${OWL_PYTHON:-python3}
cd "$ROOT"
PYTHONDONTWRITEBYTECODE=1 "$PYTHON" -m unittest discover -s qa/release_gates -p 'test_*.py' -v
printf '%s\n' 'release_gate=PASS'
