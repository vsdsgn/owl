#!/bin/sh
# Offline packaged CLI test; never loads secrets or invokes remote provider.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PYTHON=${OWL_PYTHON:-python3}
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT HUP INT TERM
cd "$ROOT"
PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 "$PYTHON" -m pip wheel --no-index --no-build-isolation --no-deps --wheel-dir "$WORK/dist" .
"$PYTHON" -m venv "$WORK/venv"
PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 "$WORK/venv/bin/python" -m pip install --no-index --no-deps "$WORK"/dist/*.whl
cd "$WORK"
cat > context.json <<'JSON'
{"schema":"owl-context-envelope-1","goal":"Continue synthetic task","source":"synthetic-only","messages":[{"role":"user","content":"Synthetic question"}],"tool_events":[],"attachments":[]}
JSON
"$WORK/venv/bin/owl-handoff" pack context.json original.owlpack
cat > provider.json <<'JSON'
{"choices":[{"finish_reason":"stop","message":{"role":"assistant","content":"OWL_REAL_PROVIDER_HANDOFF_OK","reasoning":null,"reasoning_details":[{"type":"reasoning.text","text":"PRIVATE_SYNTHETIC_HIDDEN_EXAMPLE"}]}}],"usage":{"prompt_tokens":39,"completion_tokens":10,"cost":0.00002475}}
JSON
if "$WORK/venv/bin/owl-provider-response" openrouter original.owlpack provider.json denied > rejected.log 2>&1; then
  echo 'unexpected missing explicit-loss gate' >&2
  exit 1
fi
test ! -e denied
"$WORK/venv/bin/owl-provider-response" openrouter original.owlpack provider.json imported --allow-reasoning-loss > result.json
"$WORK/venv/bin/owl-interop" project anthropic imported/context.owlpack synthetic-model outbound.json > projection.json
"$WORK/venv/bin/python" - <<'PY'
import json
from pathlib import Path
result=json.loads(Path('result.json').read_text())
receipt=json.loads(Path('imported/loss-report.json').read_text())
request=json.loads(Path('outbound.json').read_text())
assert result['provider_calls_attempted']==0
assert result['dropped_hidden_field_names']==['reasoning_details']
assert receipt['full_response_lossless'] is False
assert receipt['source_response_authenticated'] is False
assert receipt['hidden_reasoning_field_names_dropped']==['reasoning_details']
assert request['network_permitted'] is False
assert request['tool_replay_permitted'] is False
assert 'OWL_REAL_PROVIDER_HANDOFF_OK' in json.dumps(request['body'])
assert 'PRIVATE_SYNTHETIC_HIDDEN_EXAMPLE' not in json.dumps(request)
assert Path('imported/READY.json').is_file()
PY
mkdir evidence-source
"$WORK/venv/bin/python" - <<'PYTHON'
from pathlib import Path
from workledger.openrouter_probe import ALLOWED_MODEL, dry_run
from workledger.provider_shape import describe_provider_response
from workledger.portable import canonical
source = Path('evidence-source')
attempt = {
    'state': 'OUTCOME_UNKNOWN_UNTIL_RECONCILED',
    'model': ALLOWED_MODEL, 'one_post_no_retry': True,
    'max_output_tokens': 48,
    'provider_key_policy': '$50/month, NOT a lifetime cap',
    'request_sha256': dry_run()['request_sha256'],
}
response = {
    'model': ALLOWED_MODEL,
    'choices': [{'finish_reason':'stop', 'message': {
        'role':'assistant','content':'OWL_REAL_PROVIDER_HANDOFF_OK',
        'reasoning':None,'reasoning_details':[{'type':'reasoning.text',
                                            'text':'SYNTHETIC_PRIVATE_REASONING'}],
        'refusal':None,
    }}],
    'usage':{'cost':0.00002475,'prompt_tokens':39,'completion_tokens':10},
}
(source/'attempt.json').write_bytes(canonical(attempt))
(source/'provider-shape.json').write_bytes(canonical(describe_provider_response(response)))
PYTHON
"$WORK/venv/bin/owl-openrouter-recovery" accept-evidence evidence-source accepted > accepted-result.json
"$WORK/venv/bin/owl-openrouter-recovery" verify-acceptance accepted > accepted-verified.json
"$WORK/venv/bin/python" - <<'PYTHON'
import json
from pathlib import Path
receipt = json.loads(Path('accepted-result.json').read_text())
verified = json.loads(Path('accepted-verified.json').read_text())
assert receipt['paid_provider_calls_attempted'] == 0
assert verified['provider_calls_attempted'] == 0
assert verified['status'] == 'verified'
assert verified['message_count'] == 3
assert len(verified['providers']) == 4
assert 'SYNTHETIC_PRIVATE_REASONING' not in json.dumps(verified)
PYTHON
echo 'provider_response_offline_wheel_smoke=PASS'
echo 'real_shape_acceptance_wheel_smoke=PASS'
