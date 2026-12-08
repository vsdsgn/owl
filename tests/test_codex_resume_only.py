"""Opt-in official Codex native resume-only acceptance without a model turn.

Runs the verified OWL -> Moirai -> Codex event candidate pipeline and checks
official Codex app-server thread/resume and subsequent thread/read; all inside
a fresh network-isolated CODEX_HOME. Defaults to skipped in shared CI.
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

ROOT = Path('/opt/owl-isolated/staging/native-bridge-sandbox')
CODEX = shutil.which('codex')
ENABLED = os.environ.get('OWL_TEST_CODEX_RESUME_ONLY') == '1'
READY = ENABLED and PINNED_AVAILABLE and CODEX and shutil.which('bwrap') and ROOT.is_dir()


@unittest.skipUnless(READY, 'explicit sandbox-only Codex resume test not enabled')
class CodexResumeOnlyTests(unittest.TestCase):
    def test_official_codex_resume_reads_all_synthetic_messages_without_turn(self):
        version = subprocess.run([CODEX, '--version'], capture_output=True,
                                 text=True, check=True, timeout=5).stdout.strip()
        self.assertEqual(version, 'codex-cli 0.153.0')
        with tempfile.TemporaryDirectory(prefix='owl-resume-test-', dir=ROOT) as tmp:
            directory = Path(tmp)
            source = create_handoff(directory)
            native = directory/'native'
            export_native(source, 'codex', TEST_BINARY, native)
            candidate = directory/'candidate'
            stage_candidate(native, candidate)
            restored = directory/'restored'
            unpack_route(native/'source.owlroute', restored)
            original = json.loads((restored/'target.json').read_text())['messages']
            wanted = [{
                'type': 'userMessage' if msg['role'] == 'user' else 'agentMessage',
                'sha256': hashlib.sha256(msg['content'].encode()).hexdigest()
            } for msg in original]
            process = subprocess.run([sys.executable, '-m',
                                      'qa.native_reuse.codex_resume_probe', str(candidate),
                                      '--timeout','25'], capture_output=True,
                                     text=True, timeout=35, check=True)
            evidence = json.loads(process.stdout)
            self.assertTrue(evidence['resume_accepted'])
            self.assertTrue(evidence['resume_thread_id_matched'])
            self.assertTrue(evidence['read_after_resume_accepted'])
            self.assertEqual(evidence['resume_turns'], 2)
            self.assertEqual(evidence['read_after_resume_turns'], 2)
            self.assertEqual(evidence['resume_items_sha256'], wanted)
            self.assertEqual(evidence['read_after_resume_items_sha256'], wanted)
            self.assertTrue(evidence['network_disabled_by_namespace'])
            self.assertFalse(evidence['real_account_access'])
            self.assertFalse(evidence['turn_start_called'])
            self.assertFalse(evidence['tool_execution_requested'])
            self.assertFalse(evidence['paid_inference_requested'])


if __name__ == '__main__':
    unittest.main()
