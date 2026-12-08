"""Codex synthetic task loopback: actual native turn over a LOCAL mock LLM.

Runs pinned Codex 0.153.0 and scripted HTTP provider together in one isolated
Linux network namespace. The output is a new verified OWL v2 text archive.
Requires pinned sandboxed Moirai and bubblewrap. No real external inference.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

from tests.test_native_export import create_handoff
from workledger.native_export import export_native
from workledger.codex_history_candidate import stage_candidate, verify_candidate
from workledger.route_bundle import unpack_route
from workledger.assets import pack_bundle, unpack_bundle
from workledger.portable import canonical, digest
from workledger.router import _publish

ROOT = Path('/opt/owl-isolated/staging/native-bridge-sandbox')
PINNED_BINARY = '/opt/owl-isolated/staging/moirai-native-validation-20261103/bin/moirai'
CHILD = Path(__file__).resolve().parents[1] / 'qa/native_reuse/codex_fake_provider_child.py'
PROMPT = 'Continue the OWL imported test task. Reply with OWL_CODEX_LOOPBACK_DONE.'
REPLY = 'OWL_CODEX_LOOPBACK_DONE_SYNTHETIC_PRIVATE_NONLIVE_CONTEXT'


def run(output_dir):
    if not ROOT.is_dir() or not shutil.which('bwrap'):
        raise RuntimeError('mandatory Linux sandbox unavailable')
    version = subprocess.run(['/usr/bin/codex', '--version'], text=True,
                             capture_output=True, check=True, timeout=5).stdout.strip()
    if version != 'codex-cli 0.153.0':
        raise RuntimeError('unexpected Codex version')
    output_dir = Path(output_dir)
    if output_dir.exists() or output_dir.is_symlink():
        raise FileExistsError('never overwrite existing output')
    with tempfile.TemporaryDirectory(prefix='owl-codex-fake-loopback-', dir=ROOT) as td:
        root = Path(td)
        text_route = create_handoff(root)
        native = root / 'native'
        export_native(text_route, 'codex', PINNED_BINARY, native)
        candidate = root / 'candidate'
        stage_candidate(native, candidate)
        verified = verify_candidate(candidate)
        assert verified['messages'] == 3

        restored = root / 'restored'
        unpack_route(native / 'source.owlroute', restored)
        original, _, _ = unpack_bundle(restored / 'context.owlpack')
        original_messages = json.loads((restored/'target.json').read_text())['messages']
        assert len(original_messages) == 3

        sid = json.loads((candidate/'candidate-session.jsonl').read_text().splitlines()[0])['payload']['id']
        uuid.UUID(sid)
        profile = root / 'profile'
        profile.mkdir(mode=0o700)
        (profile / 'home').mkdir(mode=0o700)
        (profile / 'workspace').mkdir(mode=0o700)
        session_dir = profile/'sessions/2026/11/04'
        session_dir.mkdir(parents=True, mode=0o700)
        session_file = session_dir / ('rollout-2026-11-04T08-00-00-' + sid + '.jsonl')
        session_file.write_bytes((candidate/'candidate-session.jsonl').read_bytes())
        session_file.chmod(0o600)
        (profile / 'session_index.jsonl').write_text(
            json.dumps({'id': sid, 'thread_name': 'OWL synthetic local loopback',
                        'updated_at': '2026-11-04T08:00:00Z'}) + '\n')
        (profile / 'session_index.jsonl').chmod(0o600)
        (profile / 'session-id').write_text(sid)
        (profile / 'session-id').chmod(0o600)
        shutil.copyfile(CHILD, profile/'child.py')
        (profile/'child.py').chmod(0o600)
        command = [
            'bwrap','--unshare-net','--unshare-pid','--die-with-parent',
            '--ro-bind','/usr','/usr','--ro-bind','/bin','/bin',
            '--ro-bind','/lib','/lib','--ro-bind','/lib64','/lib64',
            '--proc','/proc','--dev-bind','/dev','/dev','--tmpfs','/tmp',
            '--bind',str(profile),'/work','--chdir','/work/workspace',
            '--setenv','HOME','/work/home','--setenv','CODEX_HOME','/work',
            '--setenv','PATH','/usr/bin:/bin',
            '/usr/bin/python3','/work/child.py'
        ]
        process = subprocess.run(command, capture_output=True, text=True,
                                 timeout=50, env={'PATH':'/usr/bin:/bin',
                                                  'LANG':'C.UTF-8','NO_PROXY':'*'})
        result_path = profile/'loopback-result.json'
        if not result_path.is_file():
            raise RuntimeError('offline Codex local provider turn failed, exit=' +
                               str(process.returncode) + ' stderr=' + process.stderr[-500:])
        result = json.loads(result_path.read_text())
        expected = original_messages + [
            {'role': 'user', 'content': PROMPT},
            {'role': 'assistant', 'content': REPLY}
        ]
        if result['before'] != original_messages:
            raise AssertionError('native Codex resumed source context incorrectly')
        if result['after'] != expected:
            raise AssertionError('real Codex turn did not preserve history and new response')
        if not (result['status'] == 'completed' and result['new_reply_exact']
                and result['model_prompt_contains_prior_marker']
                and result['model_prompt_contains_continuation']
                and result['provider_calls_local_only'] >= 1
                and result['real_provider_calls'] == 0):
            raise AssertionError('offline Codex local provider continuation unverified')

        returned = {
            'schema': 'owl-context-envelope-1',
            'goal': original['goal'],
            'source': 'codex-official-local-mock-loopback',
            'messages': result['after'],
            'tool_events': [],
            'attachments': []
        }
        archive = root/'returned.owlpack'
        pack_bundle(returned, {}, archive)
        loaded, binary, _ = unpack_bundle(archive)
        if loaded != returned or binary:
            raise AssertionError('independent OWL package validation failed')
        receipt = {
            'schema': 'owl-codex-fake-loopback-receipt-1',
            'original_messages': len(original_messages),
            'returned_messages': len(expected),
            'new_messages': len(expected) - len(original_messages),
            'all_original_messages_preserved': True,
            'new_assistant_answer_seen_in_official_codex': True,
            'source_session_uuid': sid,
            'owl_archive_sha256': digest(archive.read_bytes()),
            'model_provider_is_local_scripted_fixture': True,
            'real_provider_inference_performed': False,
            'real_provider_cost_usd': 0,
            'network_namespace_isolated': True,
            'automatic_tool_replay': False,
            'native_target_account_imported': False,
            'losses': ['codex-runtime-metadata', 'native-timestamps', 'token-accounting',
                       'tool-runtime-state', 'provider-model-identity'],
            'unproven': ['real_model_reasoning', 'Claude_Code_native_resume',
                         'cross_device_migration', 'user_account_import']
        }
        _publish(output_dir, {'returned.owlpack': archive.read_bytes(),
                              'receipt.json': canonical(receipt)})
        return {'status': 'offline_codex_mock_continuation_pass',
                'messages': len(expected),
                'synthetic_local_model_only': True, 'external_model_calls': 0,
                'result_path': str(output_dir)}
