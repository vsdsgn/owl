"""Security-focused synthetic acceptance of limited Claude Code native metadata."""
import copy
import json
import tempfile
import unittest
from pathlib import Path

from workledger.agent_jsonl import import_agent_session

PRIVATE_TITLE = 'SYNTHETIC_PRIVATE_CLAUDE_SESSION_TITLE'
HIDDEN = 'SYNTHETIC_HIDDEN_DATA_MUST_NOT_LEAK'


def example():
    session = 'synthetic-native-session'
    return [
        {'type': 'mode', 'mode': 'normal', 'sessionId': session},
        {'type': 'permission-mode', 'permissionMode': 'default', 'sessionId': session},
        {'type': 'ai-title', 'aiTitle': PRIVATE_TITLE, 'sessionId': session},
        {'type': 'user', 'uuid': 'one', 'parentUuid': None,
         'message': {'role': 'user', 'content': 'Portable user message'}},
        {'type': 'assistant', 'uuid': 'two', 'parentUuid': 'one',
         'message': {'role': 'assistant', 'content': [
             {'type': 'text', 'text': 'Portable assistant message'}]}},
        {'type': 'last-prompt', 'leafUuid': 'two', 'sessionId': session},
    ]


def write(root, rows):
    p = root / 'claude-session.jsonl'
    p.write_text(''.join(json.dumps(row) + '\n' for row in rows))
    return p


class NativeClaudeMetadataTests(unittest.TestCase):
    def test_known_metadata_audited_and_public_text_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            env, report = import_agent_session(
                'claude-code', write(root, example()), 'Continue task')
            self.assertEqual(env['messages'], [
                {'role': 'user', 'content': 'Portable user message'},
                {'role': 'assistant', 'content': 'Portable assistant message'},
            ])
            self.assertFalse(report['full_session_lossless'])
            for name in ('mode', 'permission-mode', 'ai-title', 'last-prompt'):
                self.assertEqual(report['omitted_records_or_metadata'][name], 1)
            self.assertNotIn(PRIVATE_TITLE, json.dumps(report))
            self.assertNotIn('Portable user message', json.dumps(report))
            self.assertNotIn('Portable assistant message', json.dumps(report))

    def test_unknown_fields_hidden_and_unsafe_metadata_fail_closed(self):
        changes = [
            (0, 'mode', 'plan'), (1, 'permissionMode', 'bypass'),
            (2, 'aiTitle', ''), (5, 'leafUuid', 'unknown'),
            (2, 'unknownSecret', HIDDEN), (0, 'isMeta', True),
            (5, 'hidden', HIDDEN), (4, 'thinking', HIDDEN),
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for idx, field, bad in changes:
                rows = example()
                rows[idx][field] = bad
                with self.subTest(idx=idx, field=field), self.assertRaises(ValueError):
                    import_agent_session('claude-code', write(root, rows), 'Continue')

    def test_native_tail_must_have_seen_last_message(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rows = example()
            rows.insert(3, rows.pop())
            with self.assertRaisesRegex(ValueError, 'lineage tail'):
                import_agent_session('claude-code', write(root, rows), 'Continue')


if __name__ == '__main__':
    unittest.main()
