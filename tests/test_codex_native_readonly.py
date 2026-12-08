"""Opt-in read-only official Codex 0.153.0 acceptance test for synthetic history.

Never invokes turn/start, thread/resume, shell execution or inference.
Needs a pinned Moirai fixture and executable Codex 0.153.0. Default CI skips.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests.test_native_export import PINNED_AVAILABLE, TEST_BINARY, create_handoff
from workledger.codex_history_candidate import stage_candidate
from workledger.native_export import export_native
from workledger.route_bundle import unpack_route

SANDBOX_ROOT = Path('/opt/owl-isolated/staging/native-bridge-sandbox')
CODEX_BIN = shutil.which('codex')
CODEX_READY = False
if os.environ.get('OWL_TEST_CODEX_READONLY') == '1' and CODEX_BIN:
    info = subprocess.run([CODEX_BIN, '--version'], capture_output=True, text=True, timeout=5)
    CODEX_READY = info.returncode == 0 and info.stdout.strip() == 'codex-cli 0.153.0'


@unittest.skipUnless(
    PINNED_AVAILABLE and CODEX_READY and SANDBOX_ROOT.is_dir(),
    'opt-in Codex v0.153.0 + pinned Moirai + sandbox only')
class OfficialCodexReadOnlyTests(unittest.TestCase):
    def test_list_read_and_exact_text_without_inference(self):
        with tempfile.TemporaryDirectory(prefix='codex-native-readonly-', dir=SANDBOX_ROOT) as td:
            root = Path(td)
            source = create_handoff(root)
            native = root / 'native'
            export_native(source, 'codex', TEST_BINARY, native)
            candidate = root / 'candidate'
            stage_candidate(native, candidate)
            original_bundle = native / 'source.owlroute'
            restored = root / 'restored'
            unpack_route(original_bundle, restored)
            messages = json.loads((restored / 'target.json').read_text())['messages']
            self.assertEqual(len(messages), 3)
            wanted_hashes = [hashlib.sha256(m['content'].encode('utf-8')).hexdigest()
                             for m in messages]
            records = (candidate / 'candidate-session.jsonl').read_text().splitlines()
            session_id = json.loads(records[0])['payload']['id']
            profile = root / 'isolated-codex-home'
            sessions = profile / 'sessions' / '2026' / '11' / '03'
            sessions.mkdir(parents=True, mode=0o700)
            native_file = sessions / ('rollout-2026-11-03T16-55-00-' + session_id + '.jsonl')
            native_file.write_bytes((candidate / 'candidate-session.jsonl').read_bytes())
            native_file.chmod(0o600)
            session_index = profile / 'session_index.jsonl'
            session_index.write_text(json.dumps({
                'id': session_id,
                'thread_name': 'Synthetic OWL Codex read only',
                'updated_at': '2026-11-03T16:55:00Z'
            }) + '\n')
            session_index.chmod(0o600)
            probe = Path(__file__).resolve().parents[1] / 'qa/native_reuse/codex_appserver_probe.py'
            result = subprocess.run([sys.executable, str(probe), str(profile), session_id,
                                     '--timeout', '12', '--include-turns', '--hash-content'],
                                    capture_output=True, text=True, timeout=20, check=True)
            evidence = json.loads(result.stdout)
            self.assertTrue(evidence['appserver_initialized'])
            self.assertTrue(evidence['matched_expected_id'])
            self.assertTrue(evidence['read_thread_id_match'])
            self.assertTrue(evidence['read_succeeded'])
            self.assertEqual(evidence['returned_turns'], 2)
            self.assertEqual(evidence['returned_item_types'],
                             ['userMessage', 'agentMessage', 'userMessage'])
            self.assertEqual(evidence['returned_text_sha256'], wanted_hashes)
            self.assertFalse(evidence['native_agent_resumed'])
            self.assertFalse(evidence['model_api_called'])
            self.assertFalse(evidence['tool_execution_triggered'])


if __name__ == '__main__':
    unittest.main()
