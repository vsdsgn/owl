"""OWL / Moirai generic chat symmetric, synthetic offline acceptance."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workledger.assets import pack_bundle, unpack_bundle
from workledger.moirai_chat import (
    export_chat, import_chat, parse_generic_chat, verify_package)
from workledger.portable import canonical

CLI = [sys.executable, '-m', 'workledger.moirai_chat_cli']
SECRET = 'SYNTHETIC_MOIRAI_CONTENT_NEVER_IN_RECEIPTS'


def source():
    return {'model': 'demo/model', 'messages': [
        {'role': 'system', 'content': 'Synthetic system prompt'},
        {'role': 'user', 'content': SECRET},
        {'role': 'assistant', 'content': 'Sample answer'},
    ]}


class MoiraiChatTests(unittest.TestCase):
    def test_symmetric_generic_chat_owl_chat_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'source.json').write_text(json.dumps(source(), indent=2))
            info = import_chat(root/'source.json', 'Continue safely', root/'import')
            self.assertEqual(info['messages'], 3)
            self.assertTrue(verify_package(root/'import'))
            owl, _, _ = unpack_bundle(root/'import'/'context.owlpack')
            self.assertEqual(owl['messages'], source()['messages'])
            exported = export_chat(root/'import'/'context.owlpack', 'demo/model', root/'export')
            self.assertFalse(exported['goal_injected'])
            self.assertEqual(verify_package(root/'export')['direction'], 'owl-to-moirai-chat')
            self.assertEqual(json.loads((root/'export'/'chat.json').read_text()), source())
            self.assertEqual((root/'export'/'source.owlpack').read_bytes(),
                             (root/'import'/'context.owlpack').read_bytes())
            for package in ('import', 'export'):
                self.assertNotIn(SECRET, (root/package/'loss-report.json').read_text())
                self.assertEqual((root/package/'READY.json').stat().st_mode & 0o077, 0)
                self.assertEqual((root/package).stat().st_mode & 0o077, 0)
            report = json.loads((root/'import'/'loss-report.json').read_text())
            self.assertFalse(report['source_model_preserved_in_owl'])
            self.assertFalse(report['origin_authenticated'])

    def test_explicit_goal_starts_next_user_turn(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'source.json').write_bytes(canonical(source()))
            import_chat(root/'source.json', 'Explicit next goal', root/'import')
            export_chat(root/'import'/'context.owlpack', 'destination/model',
                        root/'out', include_goal=True)
            self.assertEqual(verify_package(root/'out')['status'], 'verified')
            result = json.loads((root/'out'/'chat.json').read_text())
            self.assertEqual(len(result['messages']), 4)
            self.assertIn('Explicit next goal', result['messages'][-1]['content'])
            self.assertEqual(result['messages'][-1]['role'], 'user')
            report = json.loads((root/'out'/'loss-report.json').read_text())
            self.assertTrue(report['goal_injected_as_new_user_turn'])

    def test_reject_unknown_roles_tool_calls_media_and_extension(self):
        valid = source()
        for invalid in (
                dict(valid, metadata={'secret':'do not flatten'}),
                dict(valid, messages=[{'role':'developer', 'content':'hidden'}]),
                dict(valid, messages=[{'role':'user', 'content':[{'type':'text','text':'text'}]}]),
                dict(valid, messages=[{'role':'user','content':'ok','tool_calls':[1]}])):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                parse_generic_chat(canonical(invalid))
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for mutation in ('tool', 'attachment', 'extension', 'developer'):
                env = {'schema': 'owl-context-envelope-1', 'goal': 'Continue',
                       'source': 'synthetic', 'messages': [
                           {'role':'user', 'content':'safe'}],
                       'tool_events': [], 'attachments': []}
                if mutation == 'tool':
                    env['tool_events'] = [{'call_id': 'one', 'tool_name': 'shell',
                        'status': 'requested', 'payload': {'command': 'no'}}]
                if mutation == 'attachment':
                    env['attachments'] = [{'uri': 'ref',
                        'sha256': 'a'*64, 'media_type': 'text/plain'}]
                if mutation == 'extension':
                    env['messages'][0]['extensions'] = {'opaque': {'secret': 1}}
                if mutation == 'developer':
                    env['messages'][0]['role'] = 'developer'
                path = root/(mutation+'.owlpack')
                if mutation != 'attachment':
                    pack_bundle(env, {}, path)
                else:
                    # The normal archive packer itself rejects absent assets.
                    with self.assertRaises(ValueError):
                        pack_bundle(env, {}, path)
                    continue
                with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                    export_chat(path, 'target', root/('out-'+mutation))

    def test_reject_corruption_symlink_and_preexisting_output(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'src.json').write_bytes(canonical(source()))
            import_chat(root/'src.json', 'Goal', root/'out')
            with self.assertRaises(FileExistsError):
                import_chat(root/'src.json', 'Goal', root/'out')
            (root/'dangling').symlink_to(root/'missing')
            with self.assertRaises(FileExistsError):
                import_chat(root/'src.json', 'Goal', root/'dangling')
            (root/'out'/'loss-report.json').write_bytes(b'broken')
            with self.assertRaises(ValueError):
                verify_package(root/'out')
            (root/'symlink.json').symlink_to(root/'src.json')
            with self.assertRaises(ValueError):
                import_chat(root/'symlink.json', 'Goal', root/'another')

    def test_cli_end_to_end_is_offline(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root/'src.json').write_bytes(canonical(source()))
            operations = [
                ['import-chat', str(root/'src.json'), 'Next goal', str(root/'i')],
                ['verify', str(root/'i')],
                ['export-chat', str(root/'i'/'context.owlpack'), 'demo/model',
                 str(root/'o'), '--include-goal'],
                ['verify', str(root/'o')],
            ]
            for op in operations:
                result = subprocess.run(CLI + op, capture_output=True, text=True, check=True)
                self.assertTrue(json.loads(result.stdout)['network_permitted'] is False)
                self.assertNotIn(SECRET, result.stdout)


if __name__ == '__main__':
    unittest.main()
