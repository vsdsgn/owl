"""Safety and deterministic text reproduction for proposed Codex history events."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_native_export import PINNED_AVAILABLE, TEST_BINARY, create_handoff
from workledger.codex_history_candidate import (
    _derive, stage_candidate, verify_candidate)
from workledger.native_export import export_native
from workledger.portable import canonical, digest


def _reseal(root, changes):
    manifest_file = root / 'READY.json'
    manifest = json.loads(manifest_file.read_text())
    for filename, data in changes.items():
        (root / filename).write_bytes(data)
        manifest['files'][filename] = digest(data)
    manifest_file.write_bytes(canonical(manifest))


@unittest.skipUnless(PINNED_AVAILABLE, 'pinned Moirai/bubblewrap required')
class CodexHistoryCandidateTests(unittest.TestCase):
    def _source(self, root, fmt='codex'):
        source = create_handoff(root)
        native = root / (fmt + '-native')
        export_native(source, fmt, TEST_BINARY, native)
        return native

    def test_candidate_has_matching_events_without_changing_original(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            native = self._source(root)
            before = (native / 'native-session.jsonl').read_bytes()
            candidate = root / 'new-candidate'
            result = stage_candidate(native, candidate)
            self.assertEqual(result['status'], 'candidate_verified_offline')
            self.assertEqual(result['messages'], 3)
            self.assertEqual(result['event_msg_visible_messages'], 3)
            self.assertFalse(result['official_runtime_history_hydrated'])
            self.assertEqual((candidate / 'original-native.jsonl').read_bytes(), before)
            self.assertEqual((native / 'native-session.jsonl').read_bytes(), before)
            entries = [json.loads(x) for x in
                       (candidate / 'candidate-session.jsonl').read_text().splitlines()]
            self.assertEqual([x['type'] for x in entries],
                             ['session_meta', 'response_item', 'event_msg',
                              'response_item', 'event_msg', 'response_item', 'event_msg'])
            expected = ['user_message', 'agent_message', 'user_message']
            event_payloads = [x['payload'] for x in entries if x['type'] == 'event_msg']
            self.assertEqual([x['type'] for x in event_payloads], expected)
            self.assertEqual(verify_candidate(candidate), result)
            self.assertEqual((candidate / 'source.owlroute').read_bytes(),
                             (native / 'source.owlroute').read_bytes())
            for entry in candidate.iterdir():
                self.assertEqual(entry.stat().st_mode & 0o077, 0)
            self.assertEqual(candidate.stat().st_mode & 0o077, 0)
            with self.assertRaises(FileExistsError):
                stage_candidate(native, candidate)

    def test_resealed_candidate_text_tampering_still_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            native = self._source(root)
            candidate = root / 'new-candidate'
            stage_candidate(native, candidate)
            altered = (candidate/'candidate-session.jsonl').read_bytes()
            altered = altered.replace(b'SYNTHETIC_PRIVATE_NONLIVE_CONTEXT',
                                     b'FORGED_SYNTHETIC_CONTENT')
            _reseal(candidate, {'candidate-session.jsonl': altered})
            with self.assertRaisesRegex(ValueError, 'not deterministically derived'):
                verify_candidate(candidate)

    def test_resealed_false_runtime_receipt_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            native = self._source(root)
            candidate = root / 'new-candidate'
            stage_candidate(native, candidate)
            report = json.loads((candidate/'candidate-report.json').read_text())
            report['native_resume_verified'] = True
            _reseal(candidate, {'candidate-report.json': canonical(report)})
            with self.assertRaisesRegex(ValueError, 'misrepresents verified capability'):
                verify_candidate(candidate)

    def test_refuse_claude_format_and_unsupported_records(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            native = self._source(root, 'claude-code')
            with self.assertRaisesRegex(ValueError, 'requires verified Codex'):
                stage_candidate(native, root / 'not-written')
            self.assertFalse((root/'not-written').exists())
            codex_root = root / 'fresh-codex-fixture'
            codex_root.mkdir()
            source = self._source(codex_root)
            original = (source / 'native-session.jsonl').read_bytes()
            with self.assertRaisesRegex(ValueError, 'unmodified Moirai'):
                _derive(original + canonical({'type': 'event_msg', 'payload':
                                               {'type': 'user_message','message':'forged'}}) + b'\n')
            with self.assertRaisesRegex(ValueError, 'nonmessage'):
                _derive(original + canonical({'type': 'response_item',
                                                'payload': {'type':'function_call'}}) + b'\n')

    def test_cli_separate_stage_and_verify_without_agent_execution(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            native = self._source(root)
            dest = root/'candidate-cli'
            run = subprocess.run([sys.executable, '-m', 'workledger.route_cli',
                                  'stage-codex-candidate', str(native), str(dest)],
                                 text=True, capture_output=True, check=True)
            self.assertFalse(json.loads(run.stdout)['native_runtime_resumed'])
            ver = subprocess.run([sys.executable, '-m', 'workledger.route_cli',
                                  'verify-codex-candidate', str(dest)],
                                 text=True, capture_output=True, check=True)
            self.assertEqual(json.loads(ver.stdout)['event_msg_visible_messages'], 3)


if __name__ == '__main__':
    unittest.main()
