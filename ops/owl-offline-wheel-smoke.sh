#!/bin/sh
# Self-contained synthetic wheel acceptance; no external network or model APIs.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
PYTHON=${OWL_PYTHON:-python3}
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT HUP INT TERM
cd "$ROOT"
PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 "$PYTHON" -m pip wheel --no-index --no-build-isolation --no-deps --wheel-dir "$WORK/wheels" .
"$PYTHON" -m venv "$WORK/venv"
PIP_NO_INDEX=1 PIP_DISABLE_PIP_VERSION_CHECK=1 "$WORK/venv/bin/python" -m pip install --no-index --no-deps "$WORK"/wheels/*.whl
cd "$WORK"
"$WORK/venv/bin/owl-handoff" --help >/dev/null
"$WORK/venv/bin/owl-mvp" --help >/dev/null
"$WORK/venv/bin/owl-route" capabilities > route-capabilities.json
"$WORK/venv/bin/owl-route" matrix > route-matrix.json
"$WORK/venv/bin/owl-route" check moirai-chat request-openai --require native-resume > route-native-unproven.json
cat > fixture.json <<'JSON'
{"schema":"owl-context-envelope-1","goal":"Synthetic continue","source":"offline-fixture","messages":[{"role":"user","content":"Hello, offline fixture"}],"tool_events":[],"attachments":[]}
JSON
"$WORK/venv/bin/owl-handoff" pack fixture.json sample.owlpack
"$WORK/venv/bin/owl-mvp" demo owl-mvp-synthetic --provider anthropic --model claude-sonnet-4-5 > mvp-demo.json
"$WORK/venv/bin/owl-mvp" verify owl-mvp-synthetic > mvp-demo-verified.json
"$WORK/venv/bin/owl-mvp" prepare owlpack sample.owlpack "Synthetic continue" owl-mvp-imported --provider openrouter --model google/gemini-3.1-flash-lite > mvp-imported.json
"$WORK/venv/bin/owl-mvp" verify owl-mvp-imported > mvp-imported-verified.json
"$WORK/venv/bin/owl-route" verify-bundle owl-mvp-synthetic/handoff.owlroute > mvp-portable-verified.json
"$WORK/venv/bin/owl-route" convert owlpack sample.owlpack "Synthetic continue" request-openai route-openai --model fixture-model > route-convert.json
"$WORK/venv/bin/owl-route" verify route-openai > route-verify.json
"$WORK/venv/bin/owl-route" pack-route route-openai single-route.owlroute > route-pack.json
"$WORK/venv/bin/owl-route" verify-bundle single-route.owlroute > route-bundle-verified.json
"$WORK/venv/bin/owl-route" unpack-route single-route.owlroute restored-route > route-unpacked.json
"$WORK/venv/bin/owl-route" verify restored-route > route-restored-verified.json
# Optional installed-age encryption/decryption test, entirely in throwaway workspace.
if command -v age >/dev/null 2>&1 && command -v age-keygen >/dev/null 2>&1; then
  age-keygen -o "$WORK/test-identity.txt" > "$WORK/age-keygen.log" 2>&1
  TEST_RECIPIENT=$(age-keygen -y "$WORK/test-identity.txt")
  "$WORK/venv/bin/owl-route" encrypt-bundle single-route.owlroute route-encrypted.owlroute.age --recipient "$TEST_RECIPIENT" > age-encrypt-result.json
  "$WORK/venv/bin/owl-route" decrypt-bundle route-encrypted.owlroute.age route-decrypted.owlroute --identity "$WORK/test-identity.txt" > age-decrypt-result.json
  cmp single-route.owlroute route-decrypted.owlroute
  "$WORK/venv/bin/owl-route" verify-bundle route-decrypted.owlroute > age-verified.json
fi
cat > moirai-chat.json <<'JSON'
{"model":"fixture/model","messages":[{"role":"user","content":"Synthetic Moirai input"},{"role":"assistant","content":"Synthetic Moirai answer"}]}
JSON
"$WORK/venv/bin/owl-moirai" import-chat moirai-chat.json 'Continue synthetic route' moirai-import > moirai-import-result.json
"$WORK/venv/bin/owl-moirai" verify moirai-import > moirai-import-verified.json
"$WORK/venv/bin/owl-moirai" export-chat moirai-import/context.owlpack fixture/model moirai-export --include-goal > moirai-export-result.json
"$WORK/venv/bin/owl-moirai" verify moirai-export > moirai-export-verified.json
if "$WORK/venv/bin/owl-route" convert moirai-chat moirai-chat.json 'Continue synthetic route' owlpack route-without-loss-consent > route-rejected.json 2>&1; then
  echo 'ERROR: owl-route silently omitted source-model metadata' >&2
  exit 1
fi
test ! -e route-without-loss-consent
"$WORK/venv/bin/owl-route" convert moirai-chat moirai-chat.json 'Continue synthetic route' moirai-chat route-with-loss-consent --model fixture/model --include-goal --allow-loss source-model > route-consented.json
"$WORK/venv/bin/owl-route" verify route-with-loss-consent > route-consented-verified.json
# Explicit test-only converter: verified pinned binary + bwrap network/fs sandbox.
# Offline wheel CI never requires this optional external binary to be installed.
if [ -n "${OWL_TEST_MOIRAI_BIN:-}" ] && command -v bwrap >/dev/null 2>&1; then
  "$WORK/venv/bin/owl-route" export-native route-with-loss-consent codex native-codex-file --moirai-binary "$OWL_TEST_MOIRAI_BIN" > native-codex-result.json
  "$WORK/venv/bin/owl-route" verify-native native-codex-file > native-codex-verified.json
  "$WORK/venv/bin/owl-route" diagnose-native native-codex-file > native-codex-diagnostic.json
  "$WORK/venv/bin/owl-route" stage-codex-candidate native-codex-file codex-history-candidate > codex-history-staged.json
  "$WORK/venv/bin/owl-route" verify-codex-candidate codex-history-candidate > codex-history-verified.json
  "$WORK/venv/bin/owl-route" export-native route-with-loss-consent claude-code native-claude-file --moirai-binary "$OWL_TEST_MOIRAI_BIN" > native-claude-result.json
  "$WORK/venv/bin/owl-route" verify-native native-claude-file > native-claude-verified.json
fi
"$WORK/venv/bin/python" - <<'PYTHON'
from pathlib import Path
import hashlib, json
raw = b'\x89PNG\r\n\x1a\nSYNTHETIC_MEDIA_ONLY'
sha = hashlib.sha256(raw).hexdigest()
directory = Path('structured-assets')
directory.mkdir()
(directory/sha).write_bytes(raw)
document = {
    'schema': 'owl-structured-history-1',
    'session_id': 'synthetic-test',
    'source': 'synthetic-agent',
    'goal': 'Portable mixed media',
    'active_head': 'm2',
    'assets': [{'sha256': sha, 'media_type': 'image/png'}],
    'events': [
        {'id': 'm1', 'parent_id': None, 'kind': 'message', 'role': 'user',
         'parts': [{'type': 'text', 'text': 'Synthetic image:'},
                   {'type': 'asset', 'sha256': sha}]},
        {'id': 'c1', 'parent_id': 'm1', 'kind': 'tool_call',
         'call_id': 'cid1', 'tool_name': 'search',
         'arguments': {'query': 'synthetic'}},
        {'id': 'r1', 'parent_id': 'c1', 'kind': 'tool_result',
         'call_id': 'cid1', 'status': 'completed',
         'output': {'result': 'synthetic'}},
        {'id': 'm2', 'parent_id': 'r1', 'kind': 'message',
         'role': 'assistant', 'parts': [{'type': 'text', 'text': 'Finished'}]},
    ],
}
Path('structured-history.json').write_text(json.dumps(document))
PYTHON
"$WORK/venv/bin/owl-structured" pack structured-history.json structured-assets structured.owlpack > structured-pack.json
"$WORK/venv/bin/owl-structured" verify structured.owlpack > structured-verify.json
"$WORK/venv/bin/owl-structured" extract structured.owlpack structured-restored > structured-extract.json
# Build a separate tool-free selected branch for image-bearing API request checks.
"$WORK/venv/bin/python" - <<'PYTHON'
from pathlib import Path
import json
source = json.loads(Path('structured-history.json').read_text())
source['events'] = [
    source['events'][0],
    {'id':'m2','parent_id':'m1','kind':'message','role':'assistant',
     'parts':[{'type':'text','text':'Synthetic answer'}]},
]
Path('structured-vision.json').write_text(json.dumps(source))
PYTHON
"$WORK/venv/bin/owl-structured" pack structured-vision.json structured-assets structured-vision.owlpack > structured-vision-pack.json
"$WORK/venv/bin/owl-structured" project-images structured-vision.owlpack gemini fixture-model structured-image-request > structured-image-result.json
"$WORK/venv/bin/owl-structured" verify-images structured-image-request > structured-image-verified.json
# Explicit PDF and WAV provider API shape smoke; no network inference.
"$WORK/venv/bin/python" - <<'PYTHON'
from pathlib import Path
import json, hashlib
directory = Path('structured-assets')
base = json.loads(Path('structured-vision.json').read_text())
for kind, binary, mime in [
    ('pdf', b'%PDF-1.4\n%%EOF\n', 'application/pdf'),
    ('audio', b'RIFF'+b'\0'*4+b'WAVE'+b'OWL_SYNTHETIC_AUDIO', 'audio/wav'),
    ('video', b'\0\0\0\x18ftypmp42\0\0\0\0mp42isom', 'video/mp4'),
]:
    sha = hashlib.sha256(binary).hexdigest()
    (directory/sha).write_bytes(binary)
    graph = json.loads(json.dumps(base))
    graph['assets'] = [{'sha256': sha, 'media_type': mime}]
    graph['events'][0]['parts'][1]['sha256'] = sha
    Path('structured-'+kind+'.json').write_text(json.dumps(graph))
PYTHON
"$WORK/venv/bin/owl-structured" pack structured-pdf.json structured-assets structured-pdf.owlpack > structured-pdf-pack.json
"$WORK/venv/bin/owl-structured" project-media structured-pdf.owlpack anthropic fixture-model structured-pdf-request > structured-pdf-result.json
"$WORK/venv/bin/owl-structured" verify-media structured-pdf-request > structured-pdf-verified.json
"$WORK/venv/bin/owl-structured" pack structured-audio.json structured-assets structured-audio.owlpack > structured-audio-pack.json
"$WORK/venv/bin/owl-structured" project-media structured-audio.owlpack gemini fixture-model structured-audio-request > structured-audio-result.json
"$WORK/venv/bin/owl-structured" verify-media structured-audio-request > structured-audio-verified.json
"$WORK/venv/bin/owl-structured" pack structured-video.json structured-assets structured-video.owlpack > structured-video-pack.json
"$WORK/venv/bin/owl-structured" project-media structured-video.owlpack gemini fixture-model structured-video-request > structured-video-result.json
"$WORK/venv/bin/owl-structured" verify-media structured-video-request > structured-video-verified.json
cat > supplied-response.json <<'JSON'
{"content":[{"type":"text","text":"Synthetic second model answer"}],"stop_reason":"end_turn"}
JSON
"$WORK/venv/bin/owl-bridge" prepare sample.owlpack anthropic fixture-model bridge-prepared > bridge-prepared.json
"$WORK/venv/bin/owl-bridge" verify-prepared bridge-prepared > bridge-prepared-verified.json
"$WORK/venv/bin/owl-bridge" accept bridge-prepared supplied-response.json bridge-accepted > bridge-accepted.json
"$WORK/venv/bin/owl-bridge" verify-accepted bridge-accepted > bridge-accepted-verified.json
"$WORK/venv/bin/owl-bridge" prepare bridge-accepted/context.owlpack gemini fixture-model bridge-next > bridge-next.json
"$WORK/venv/bin/owl-bridge" verify-prepared bridge-next > bridge-next-verified.json
"$WORK/venv/bin/owl-handoff" inspect sample.owlpack
"$WORK/venv/bin/owl-handoff" text sample.owlpack handoff.txt
"$WORK/venv/bin/owl-handoff" request sample.owlpack openai fake-model request.json
"$WORK/venv/bin/owl-compat" sample.owlpack > compat.json
cat > openai-wire.json <<'JSON'
{"messages":[{"role":"system","content":"Synthetic instruction"},{"role":"user","content":"Synthetic user question"},{"role":"assistant","content":"Synthetic previous reply"}]}
JSON
"$WORK/venv/bin/owl-interop" capabilities > wire-capabilities.json
"$WORK/venv/bin/owl-interop" import-wire openai openai-wire.json 'Continue synthetic task' wire-output > wire-result.json
"$WORK/venv/bin/owl-interop" verify wire-output > wire-verified.json
"$WORK/venv/bin/owl-interop" project anthropic wire-output/context.owlpack fixture-model wire-anthropic.json > wire-projection.json
cat > codex-agent.jsonl <<'JSONL'
{"type":"session_meta","payload":{"id":"synthetic-session"}}
{"type":"response_item","payload":{"type":"message","role":"user","content":[{"type":"input_text","text":"Synthetic agent instruction"}]}}
{"type":"response_item","payload":{"type":"message","role":"assistant","content":[{"type":"output_text","text":"Synthetic agent answer"}]}}
JSONL
"$WORK/venv/bin/owl-agent" import-jsonl codex codex-agent.jsonl 'Continue synthetic agent task' agent-output > agent-result.json
"$WORK/venv/bin/owl-interop" project gemini agent-output/context.owlpack fixture-model agent-gemini.json > agent-project.json
cat > conversations.json <<'JSON'
[{"id":"synthetic-id-1","title":"PRIVATE SYNTHETIC TITLE","current_node":"a","mapping":{"a":{"parent":null,"message":{"author":{"role":"user"},"content":{"content_type":"text","parts":["Synthetic batch message"]}}}}},{"id":"synthetic-id-2","current_node":"a","mapping":{"a":{"parent":null,"message":{"author":{"role":"assistant"},"metadata":{"channel":"analysis"},"content":{"content_type":"text","parts":["Do not export this hidden message"]}}}}}]
JSON
"$WORK/venv/bin/owl-handoff" batch-chatgpt conversations.json batch-output > batch-result.json
"$WORK/venv/bin/owl-handoff" verify-chatgpt-batch batch-output > batch-verified.json
mkdir export-sharded
cp conversations.json export-sharded/conversations-000.json
cat > export-sharded/conversations-001.json <<'JSON'
[{"id":"synthetic-id-3","current_node":"a","mapping":{"a":{"parent":null,"message":{"author":{"role":"user"},"content":{"content_type":"text","parts":["Second shard, synthetic"]}}}}}]
JSON
"$WORK/venv/bin/owl-handoff" batch-chatgpt export-sharded sharded-output > sharded-result.json
"$WORK/venv/bin/owl-handoff" verify-chatgpt-batch sharded-output > sharded-verified.json
"$WORK/venv/bin/python" - <<'PY'
from pathlib import Path
import json
text = Path('handoff.txt').read_text(encoding='utf-8')
request = json.loads(Path('request.json').read_text(encoding='utf-8'))
assert 'Hello, offline fixture' in text
assert request['network_permitted'] is False
assert request['provider'] == 'openai'
assert Path('sample.owlpack').stat().st_size > 0
structured_meta = json.loads(Path('structured-verify.json').read_text())
assert structured_meta['event_types'] == {
    'message': 2, 'tool_call': 1, 'tool_result': 1}
assert structured_meta['binary_assets'] == 1
assert structured_meta['tool_calls_executed'] == 0
assert structured_meta['network_permitted'] is False
structured_original = json.loads(Path('structured-history.json').read_text())
structured_copy = json.loads(Path('structured-restored/history.json').read_text())
assert structured_original == structured_copy
structured_sha = structured_original['assets'][0]['sha256']
assert Path('structured-restored/assets', structured_sha).read_bytes() == Path('structured-assets', structured_sha).read_bytes()
vision_meta = json.loads(Path('structured-image-verified.json').read_text())
assert vision_meta['status'] == 'verified'
assert vision_meta['media_types_projected'] == ['image/png']
assert vision_meta['provider_calls_made'] == 0
assert vision_meta['network_permitted'] is False
vision_request = json.loads(Path('structured-image-request/request.json').read_text())
assert vision_request['provider'] == 'gemini'
assert vision_request['network_permitted'] is False
assert vision_request['tool_replay_permitted'] is False
assert json.loads(Path('structured-pdf-verified.json').read_text())['media_types_projected'] == ['application/pdf']
assert json.loads(Path('structured-audio-verified.json').read_text())['media_types_projected'] == ['audio/wav']
assert json.loads(Path('structured-video-verified.json').read_text())['media_types_projected'] == ['video/mp4']
assert json.loads(Path('structured-pdf-request/request.json').read_text())['body']['messages'][0]['content'][1]['type'] == 'document'
assert json.loads(Path('structured-audio-request/request.json').read_text())['body']['contents'][0]['parts'][1]['inlineData']['mimeType'] == 'audio/wav'
bridge_result = json.loads(Path('bridge-accepted-verified.json').read_text())
assert bridge_result['status'] == 'verified'
assert bridge_result['message_count'] == 2
assert bridge_result['network_permitted'] is False
assert json.loads(Path('bridge-next-verified.json').read_text())['status'] == 'verified'
assert Path('bridge-next/request.json').stat().st_mode & 0o077 == 0
compat = json.loads(Path('compat.json').read_text(encoding='utf-8'))
assert compat['providers']['anthropic']['text_request_supported'] is True
assert compat['release_ready'] is False
assert compat['network_permitted'] is False
batch = json.loads(Path('batch-result.json').read_text(encoding='utf-8'))
assert batch['conversation_count'] == 2
assert batch['imported_count'] == 1 and batch['skipped_count'] == 1
loss = Path('batch-output/loss-report.json').read_text(encoding='utf-8')
assert 'PRIVATE SYNTHETIC TITLE' not in loss
assert 'Do not export this hidden message' not in loss
assert Path('batch-output/000001.owlpack').is_file()
assert not Path('batch-output/000002.owlpack').exists()
assert Path('batch-output/READY.json').is_file()
verified = json.loads(Path('batch-verified.json').read_text(encoding='utf-8'))
assert verified['status'] == 'verified'
assert verified['imported_count'] == 1
assert verified['skipped_count'] == 1
assert verified['authenticity_verified'] is False
wire_caps = json.loads(Path('wire-capabilities.json').read_text(encoding='utf-8'))
assert len(wire_caps['adapters']) == 4
assert wire_caps['network_permitted'] is False
wire_result = json.loads(Path('wire-result.json').read_text(encoding='utf-8'))
assert wire_result['message_count'] == 3
assert wire_result['account_migration'] is False
wire_verified = json.loads(Path('wire-verified.json').read_text(encoding='utf-8'))
assert wire_verified['status'] == 'verified'
assert wire_verified['message_count'] == 3
assert wire_verified['authenticity_verified'] is False
wire_request = json.loads(Path('wire-anthropic.json').read_text(encoding='utf-8'))
assert wire_request['network_permitted'] is False
assert wire_request['body']['system'] == 'Synthetic instruction'
agent_result = json.loads(Path('agent-result.json').read_text(encoding='utf-8'))
assert agent_result['messages'] == 2
assert agent_result['full_session_lossless'] is False
assert Path('agent-output/READY.json').is_file()
assert json.loads(Path('agent-gemini.json').read_text(encoding='utf-8'))['network_permitted'] is False
shards = json.loads(Path('sharded-result.json').read_text(encoding='utf-8'))
assert shards['source_file_count'] == 2
assert shards['conversation_count'] == 3
assert shards['imported_count'] == 2
assert shards['skipped_count'] == 1
assert json.loads(Path('sharded-verified.json').read_text(encoding='utf-8'))['status'] == 'verified'
moirai_in = json.loads(Path('moirai-import-verified.json').read_text())
moirai_out = json.loads(Path('moirai-export-verified.json').read_text())
assert moirai_in['status'] == moirai_out['status'] == 'verified'
assert moirai_in['network_permitted'] is False
assert moirai_out['network_permitted'] is False
assert len(json.loads(Path('moirai-export/chat.json').read_text())['messages']) == 3
route_capabilities = json.loads(Path('route-capabilities.json').read_text())
assert len(route_capabilities['sources']) == 9
assert len(route_capabilities['targets']) == 6
matrix = json.loads(Path('route-matrix.json').read_text())
assert matrix['declared_routes'] == 54
assert matrix['verified_native_resumes'] == 0
assert all(not row['native_runtime_resume_verified'] for row in matrix['routes'])
assert json.loads(Path('route-native-unproven.json').read_text())['can_proceed'] is False
route_verify = json.loads(Path('route-verify.json').read_text())
assert route_verify['status'] == 'verified'
assert route_verify['network_permitted'] is False
assert json.loads(Path('route-bundle-verified.json').read_text())['status'] == 'verified'
assert json.loads(Path('route-restored-verified.json').read_text())['status'] == 'verified'
assert json.loads(Path('route-pack.json').read_text())['native_resume_verified'] is False
assert Path('single-route.owlroute').is_file()
assert {p.name for p in Path('route-openai').iterdir()} == {p.name for p in Path('restored-route').iterdir()}
for p in Path('route-openai').iterdir():
    assert p.read_bytes() == (Path('restored-route')/p.name).read_bytes()
consented = json.loads(Path('route-consented.json').read_text())
assert consented['acknowledged_losses'] == ['source-model']
assert json.loads(Path('route-consented-verified.json').read_text())['status'] == 'verified'
if Path('native-codex-verified.json').exists():
    assert json.loads(Path('native-codex-verified.json').read_text())['messages'] == 3
    assert json.loads(Path('native-claude-verified.json').read_text())['messages'] == 3
    assert json.loads(Path('native-codex-result.json').read_text())['native_runtime_resumed'] is False
    diagnosis = json.loads(Path('native-codex-diagnostic.json').read_text())
    assert diagnosis['response_item_messages'] == 3
    assert diagnosis['event_msg_visible_messages'] == 0
    assert diagnosis['readiness'] == 'blocked_missing_history_events'
    assert diagnosis['native_resume_verified'] is False
    history = json.loads(Path('codex-history-verified.json').read_text())
    assert history['status'] == 'candidate_verified_offline'
    assert history['event_msg_visible_messages'] == 3
    assert history['official_runtime_history_hydrated'] is False
    assert history['native_runtime_resumed'] is False
    assert json.loads(Path('native-claude-result.json').read_text())['native_runtime_resumed'] is False
print('offline_wheel_smoke=PASS')
PY
