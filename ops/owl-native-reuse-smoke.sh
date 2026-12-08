#!/bin/sh
# Explicit opt-in, synthetic-only, offline native Codex artifact acceptance.
# USAGE: sh ops/owl-native-reuse-smoke.sh /path/to/unpacked/sessionport/package /isolated/sandbox/root
set -eu
REPO=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
PY=${OWL_PYTHON:-python3}
PACKAGE=${1:-}
SANDBOX=${2:-}
if [ -z "$PACKAGE" ] || [ -z "$SANDBOX" ]; then
  echo "usage: sh ops/owl-native-reuse-smoke.sh PACKAGE_DIR ABSOLUTE_ISOLATED_SANDBOX" >&2
  exit 2
fi
case "$SANDBOX" in /*) ;; *) echo "absolute isolated sandbox required" >&2; exit 2 ;; esac
if [ ! -d "$SANDBOX" ] || [ -L "$SANDBOX" ] || [ ! -f "$PACKAGE/package.json" ]; then
  echo "missing or unsafe sandbox/package" >&2
  exit 2
fi
WORK=$(mktemp -d "$SANDBOX/native-roundtrip-XXXXXXXX")
chmod 700 "$WORK"
cd "$WORK"
cat > original.json <<'JSON'
{"model":"fixture/model","messages":[{"role":"user","content":"SYNTHETIC_OWL_NATIVE_HANDOFF_V1"},{"role":"assistant","content":"SYNTHETIC_RESPONSE_STAYS_VISIBLE"}]}
JSON
PYTHONPATH="$REPO" "$PY" -m workledger.moirai_chat_cli import-chat original.json "Continue synthetic native task" imported > import-status.json
PYTHONPATH="$REPO" "$PY" -m workledger.moirai_chat_cli verify imported > import-verified.json
PYTHONPATH="$REPO" "$PY" -m workledger.moirai_chat_cli export-chat imported/context.owlpack fixture/model exported --include-goal > export-status.json
PYTHONPATH="$REPO" "$PY" -m workledger.moirai_chat_cli verify exported > export-verified.json
node "$REPO/qa/native_reuse/sessionport_codex.mjs" "$PACKAGE" "$WORK/exported/chat.json" "$WORK/native" > native-status.json
NATIVE=$(find "$WORK/native/codex/sessions" -type f -name '*.jsonl')
if [ -z "$NATIVE" ] || [ "$(printf '%s\n' "$NATIVE" | wc -l)" -ne 1 ]; then
  echo "missing or duplicate sandbox native session" >&2
  exit 1
fi
PYTHONPATH="$REPO" "$PY" -m workledger.agent_cli import-jsonl codex "$NATIVE" "Continue synthetic native task" restored > restored-status.json
PYTHONPATH="$REPO" "$PY" - "$WORK" "$NATIVE" <<'PYTHON'
import json, pathlib, sys
from workledger.assets import unpack_bundle
root = pathlib.Path(sys.argv[1])
native = pathlib.Path(sys.argv[2])
chat = json.loads((root / "exported/chat.json").read_text())
env, attachments, _ = unpack_bundle(root / "restored/context.owlpack")
assert not attachments and env["tool_events"] == []
assert env["messages"] == chat["messages"], "source -> native -> OWL changed visible text"
assert len(chat["messages"]) == 3
status = json.loads((root / "native-status.json").read_text())
assert status["real_runtime_resumption_verified"] is False
assert status["native_agent_process_invoked"] is False
assert status["network_permitted"] is False
assert native.stat().st_mode & 0o077 == 0
records = [json.loads(x) for x in native.read_text().splitlines() if x.strip()]
for row in records:
    if row["type"] == "turn_context":
        assert row["payload"]["approval_policy"] == "on-request"
        assert row["payload"]["sandbox_policy"] == {"type": "read-only"}
    if row["type"] == "response_item" and row["payload"]["role"] == "assistant":
        assert row["payload"]["content"][0]["type"] == "output_text"
print("OWL_TO_CODEX_NATIVE_ARTIFACT_TO_OWL=PASS")
PYTHON
printf '%s\n' '{"model":"fixture/model","messages":[{"role":"system","content":"Must not silently drop this"}]}' > unsupported.json
if node "$REPO/qa/native_reuse/sessionport_codex.mjs" "$PACKAGE" "$WORK/unsupported.json" "$WORK/blocked-native" > rejected.log 2>&1; then
  echo "ERROR: unsupported system role silently accepted" >&2
  exit 1
fi
test ! -e "$WORK/blocked-native"
printf 'native_sandbox_evidence=%s\n' "$WORK"
printf 'native_agent_runtime=NOT_INVOKED\n'
