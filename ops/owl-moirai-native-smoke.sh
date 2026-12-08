#!/bin/sh
# Explicit opt-in, synthetic-only OWL -> pinned Moirai -> native JSONL -> OWL.
# Requires separately audited/built Moirai binary and no access to real stores.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PY=${OWL_PYTHON:-python3}
BIN=${1:-}
SANDBOX=${2:-}
if [ -z "$BIN" ] || [ -z "$SANDBOX" ]; then
    echo 'usage: sh ops/owl-moirai-native-smoke.sh ABS_MOIRAI_BINARY ABS_TEST_SANDBOX' >&2
    exit 2
fi
case "$BIN" in /*) ;; *) echo 'absolute binary required' >&2; exit 2;; esac
case "$SANDBOX" in /opt/owl-isolated/staging/*) ;; *) echo 'isolated staging sandbox required' >&2; exit 2;; esac
test -x "$BIN" && test -d "$SANDBOX" && test ! -L "$SANDBOX"
WORK=$(mktemp -d "$SANDBOX/owl-moirai-e2e-XXXXXXXX")
chmod 700 "$WORK"
mkdir -m 700 "$WORK/isolated-home"
export HOME="$WORK/isolated-home"
cd "$WORK"
cat > source.json <<'JSON'
{"model":"synthetic/model","messages":[{"role":"user","content":"SYNTHETIC_OWL_MOIRAI_USER"},{"role":"assistant","content":"SYNTHETIC_OWL_MOIRAI_ASSISTANT"}]}
JSON
PYTHONPATH="$ROOT" "$PY" -m workledger.route_cli convert \
    moirai-chat source.json 'SYNTHETIC_OWL_MOIRAI_NEXT_GOAL' \
    owlpack first-owl --allow-loss source-model > first-result.json
PYTHONPATH="$ROOT" "$PY" -m workledger.route_cli verify first-owl > first-verified.json
PYTHONPATH="$ROOT" "$PY" -m workledger.route_cli convert \
    owlpack first-owl/context.owlpack 'SYNTHETIC_OWL_MOIRAI_NEXT_GOAL' \
    moirai-chat native-export --model synthetic-model --include-goal > second-result.json
PYTHONPATH="$ROOT" "$PY" -m workledger.route_cli verify native-export > second-verified.json
"$BIN" inspect native-export/target.json --from simple --json > moirai-inspected.json
"$BIN" convert native-export/target.json --from simple --to codex --out native-codex.jsonl
"$BIN" convert native-export/target.json --from simple --to claude_code --out native-claude.jsonl
PYTHONPATH="$ROOT" "$PY" - "$WORK" <<'PYTHON'
import json, pathlib, sys
from workledger.agent_jsonl import import_agent_session
root=pathlib.Path(sys.argv[1])
target=json.loads((root/'native-export/target.json').read_text())
expected=target['messages']
assert len(expected)==3
assert expected[-1]['role']=='user'
assert 'SYNTHETIC_OWL_MOIRAI_NEXT_GOAL' in expected[-1]['content']
inspected=json.loads((root/'moirai-inspected.json').read_text())
assert inspected['format']=='simple' and inspected['messages']==3
checks={}
for name, source in [('codex','native-codex.jsonl'),
                     ('claude-code','native-claude.jsonl')]:
    env, report=import_agent_session(
        name, root/source, 'SYNTHETIC_OWL_MOIRAI_NEXT_GOAL')
    assert env['messages']==expected
    checks[name]={'text_roles_order':'PASS','messages':len(expected),
                  'native_runtime_resume':False}
receipt={'schema':'owl-moirai-native-evidence-1','formats':checks,
         'upstream_canonical_format':'simple',
         'native_agent_launched':False,'provider_calls_made':0,
         'official_native_runtime_resume_verified':False,
         'network_model_calls_permitted':False}
(root/'evidence.json').write_text(json.dumps(receipt,sort_keys=True)+'\n')
print(json.dumps(receipt,sort_keys=True))
PYTHON
echo "synthetic_fixture_dir=$WORK"
