"""Independent metadata-only preflight tests, all synthetic."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workledger.assets import pack_bundle
from workledger.compat_cli import inspect_compatibility

PRIVATE = 'SYNTHETIC_PRIVATE_TEXT_MUST_NOT_LEAK'


def context(messages, events=None):
    return {'schema': 'owl-context-envelope-1', 'goal': 'synthetic only',
            'source': 'test-fixture', 'messages': messages,
            'tool_events': events or [], 'attachments': []}


class OfflineCompatibilityTests(unittest.TestCase):
    def create(self, root, messages, events=None):
        path = root / 'context.owlpack'
        pack_bundle(context(messages, events), {}, path)
        return path

    def test_plain_text_supported_for_four_wire_shapes(self):
        with tempfile.TemporaryDirectory() as temp:
            bundle = self.create(Path(temp), [{'role': 'user', 'content': PRIVATE}])
            report = inspect_compatibility(bundle)
            self.assertEqual(report['message_count'], 1)
            self.assertTrue(all(p['text_request_supported'] for p in report['providers'].values()))
            self.assertFalse(report['release_ready'])
            self.assertFalse(report['native_account_transfer_supported'])
            self.assertFalse(report['network_permitted'])
            self.assertFalse(report['model_inference_performed'])
            self.assertNotIn(PRIVATE, json.dumps(report))

    def test_developer_role_does_not_silently_demote(self):
        with tempfile.TemporaryDirectory() as temp:
            bundle = self.create(Path(temp), [
                {'role': 'developer', 'content': PRIVATE},
                {'role': 'user', 'content': 'hello'}])
            report = inspect_compatibility(bundle)['providers']
            self.assertTrue(report['openai']['text_request_supported'])
            self.assertTrue(report['openrouter']['text_request_supported'])
            self.assertFalse(report['anthropic']['text_request_supported'])
            self.assertFalse(report['gemini']['text_request_supported'])

    def test_tool_events_refuse_all_provider_request_shapes(self):
        with tempfile.TemporaryDirectory() as temp:
            bundle = self.create(Path(temp), [{'role': 'user', 'content': PRIVATE}], [
                {'call_id': 'synthetic', 'tool_name': 'noop', 'status': 'completed', 'payload': {'opaque': True}}])
            report = inspect_compatibility(bundle)
            self.assertEqual(report['tool_event_count'], 1)
            self.assertTrue(all(not p['text_request_supported'] for p in report['providers'].values()))

    def test_cli_prints_only_metadata_and_fails_on_invalid_archive(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            bundle = self.create(root, [{'role': 'user', 'content': PRIVATE}])
            cmd = [sys.executable, '-m', 'workledger.compat_cli']
            good = subprocess.run(cmd + [str(bundle)], capture_output=True, text=True)
            self.assertEqual(good.returncode, 0, good.stderr)
            self.assertNotIn(PRIVATE, good.stdout + good.stderr)
            self.assertIn('context_sha256', json.loads(good.stdout))
            bad = subprocess.run(cmd + [str(root / 'missing.owlpack')], capture_output=True, text=True)
            self.assertNotEqual(bad.returncode, 0)


if __name__ == '__main__':
    unittest.main()
