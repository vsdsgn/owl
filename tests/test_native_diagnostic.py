"""Read-only Codex 0.153.0 native history diagnostic acceptance checks."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_native_export import PINNED_AVAILABLE, TEST_BINARY, create_handoff
from workledger.native_diagnostic import CODEX_PARSER_COMMIT, diagnose_native
from workledger.native_export import export_native, verify_native

CLI = [sys.executable, '-m', 'workledger.route_cli']


@unittest.skipUnless(PINNED_AVAILABLE, 'requires pinned Moirai test-only binary and bwrap')
class NativeDiagnosticTests(unittest.TestCase):
    def test_moirai_codex_only_response_items_cannot_hydrate_legacy_history(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = create_handoff(root)
            native = root/'codex-native'
            export_native(source, 'codex', TEST_BINARY, native)
            checked = diagnose_native(native)
            self.assertEqual(checked['schema'], 'owl-native-readiness-diagnostic-1')
            self.assertEqual(checked['official_source_commit'], CODEX_PARSER_COMMIT)
            self.assertEqual(checked['verified_portable_messages'], 3)
            self.assertEqual(checked['response_item_messages'], 3)
            self.assertEqual(checked['event_msg_visible_messages'], 0)
            self.assertFalse(checked['required_history_event_stream_present'])
            self.assertEqual(checked['readiness'], 'blocked_missing_history_events')
            self.assertFalse(checked['native_agent_invoked'])
            self.assertFalse(checked['native_resume_verified'])
            self.assertNotIn('SYNTHETIC_PRIVATE_NONLIVE_CONTEXT', json.dumps(checked))
            a = subprocess.run(CLI + ['diagnose-native', str(native)],
                               check=True, text=True, capture_output=True)
            self.assertEqual(json.loads(a.stdout), checked)

    def test_claude_is_marked_unverified_not_assumed_compatible(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = create_handoff(root)
            native = root/'claude-native'
            export_native(source, 'claude-code', TEST_BINARY, native)
            checked = diagnose_native(native)
            self.assertEqual(checked['analysis'], 'claude_runtime_not_inspected')
            self.assertEqual(checked['readiness'], 'not_verified')
            self.assertFalse(checked['native_resume_verified'])
            self.assertEqual(checked['verified_portable_messages'], 3)

    def test_corrupt_native_file_cannot_pass_readiness_gate(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            source = create_handoff(root)
            native = root/'codex-native'
            export_native(source, 'codex', TEST_BINARY, native)
            file = native/'native-session.jsonl'
            file.write_bytes(file.read_bytes()+b'INVALID')
            with self.assertRaises(ValueError):
                diagnose_native(native)


if __name__ == '__main__':
    unittest.main()
