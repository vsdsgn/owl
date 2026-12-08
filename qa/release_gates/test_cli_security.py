"""Subprocess-level synthetic checks for security issue regressions."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workledger.assets import unpack_bundle


CLI = [sys.executable, '-m', 'workledger.handoff_cli']


def invoke(*args):
    return subprocess.run(CLI + list(map(str, args)), text=True, capture_output=True)


def fixture(root):
    raw = root / 'input.json'
    raw.write_text(json.dumps({'schema': 'owl-context-envelope-1',
                               'goal': 'Synthetic goal', 'source': 'fixture',
                               'messages': [{'role': 'user', 'content': 'synthetic'}],
                               'tool_events': [], 'attachments': []}), encoding='utf-8')
    return raw


def export(root, fields):
    message = {'author': {'role': 'assistant'}, 'content': {'content_type': 'text', 'parts': ['synthetic']}}
    message.update(fields)
    raw = root / 'conversations.json'
    raw.write_text(json.dumps([{'id': 'synthetic-id', 'current_node': 'turn',
                                'mapping': {'turn': {'parent': None, 'message': message}}}]), encoding='utf-8')
    return raw


class ProtectedOutputs(unittest.TestCase):
    def test_pack_keeps_regular_file(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = fixture(root)
            target = root / 'archive.owlpack'
            target.write_bytes(b'UNCHANGED SYNTHETIC FILE')
            result = invoke('pack', source, target)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(target.read_bytes(), b'UNCHANGED SYNTHETIC FILE')
            self.assertFalse(list(root.glob('.owl-handoff-*')))

    def test_import_keeps_dangling_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = export(root, {})
            target = root / 'archive.owlpack'
            target.symlink_to(root / 'absent')
            result = invoke('import-chatgpt', source, 'synthetic-id', 'Synthetic goal', target)
            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(target.is_symlink())
            self.assertFalse((root / 'absent').exists())
            self.assertFalse(list(root.glob('.owl-handoff-*')))

    def test_output_private_and_verified(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = fixture(root)
            target = root / 'archive.owlpack'
            result = invoke('pack', source, target)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(target.stat().st_mode & 0o077, 0)
            checked, assets, _ = unpack_bundle(target)
            self.assertEqual(checked['goal'], 'Synthetic goal')
            self.assertEqual(assets, {})
            self.assertFalse(list(root.glob('.owl-handoff-*')))

    def test_two_writers_only_one_wins(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = fixture(root)
            target = root / 'archive.owlpack'
            cmd = CLI + ['pack', str(source), str(target)]
            processes = [subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
                         for _ in range(2)]
            results = [process.communicate(timeout=10) for process in processes]
            statuses = [process.returncode for process in processes]
            self.assertEqual(sum(status == 0 for status in statuses), 1, (statuses, results))
            unpack_bundle(target)
            self.assertFalse(list(root.glob('.owl-handoff-*')))


class PrivateTurnCli(unittest.TestCase):
    def test_hidden_turn_audits_not_importable_and_creates_no_archive(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = export(root, {'recipient': 'python', 'metadata': {'channel': 'analysis',
                                                         'is_visually_hidden_from_conversation': True}})
            audit = root / 'audit.json'
            report = invoke('audit-chatgpt', source, 'synthetic-id', audit)
            self.assertEqual(report.returncode, 0, report.stderr)
            self.assertFalse(json.loads(audit.read_text())['selected_text_importable'])
            target = root / 'archive.owlpack'
            result = invoke('import-chatgpt', source, 'synthetic-id', 'Synthetic goal', target)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(target.exists())


if __name__ == '__main__':
    unittest.main()
