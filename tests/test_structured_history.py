"""Synthetic image/audio attachments, branches and tool input/output evidence."""
import copy
import os
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workledger.assets import unpack_bundle
from workledger.portable import canonical, digest
from workledger.structured_history import (
    pack_history, inspect_history, extract_history, validate_history,
)
from workledger.vendor_requests import build_request

CLI = [sys.executable, '-m', 'workledger.structured_cli']
SENTINEL = 'SYNTHETIC_NONEXECUTABLE_TOOL_PAYLOAD'


def fixture():
    png = b'\x89PNG\r\n\x1a\n' + b'SYNTHETIC_PNG_PLACEHOLDER'
    wav = b'RIFF' + b'\x00\x00\x00\x00WAVE' + b'SYNTHETIC_WAV_PLACEHOLDER'
    image_id = digest(png)
    audio_id = digest(wav)
    h = {
        'schema': 'owl-structured-history-1',
        'session_id': 'session-synthetic',
        'source': 'agent-export-fixture',
        'goal': 'Carry multimodal context into another agent',
        'events': [
            {'id': 'msg1', 'parent_id': None, 'kind': 'message', 'role': 'user',
             'parts': [
                 {'type': 'text', 'text': 'Explain the picture, with audio reference.'},
                 {'type': 'asset', 'sha256': image_id},
                 {'type': 'text', 'text': 'And preserve this clip too.'},
                 {'type': 'asset', 'sha256': audio_id},
             ]},
            {'id': 'toolcall1', 'parent_id': 'msg1', 'kind': 'tool_call',
             'call_id': 'call-1', 'tool_name': 'shell',
             'arguments': {'command': 'touch ' + SENTINEL}},
            {'id': 'toolres1', 'parent_id': 'toolcall1', 'kind': 'tool_result',
             'call_id': 'call-1', 'status': 'completed',
             'output': {'stdout': 'synthetic result', 'exit_code': 0}},
            {'id': 'main-reply', 'parent_id': 'toolres1', 'kind': 'message',
             'role': 'assistant', 'parts': [{'type': 'text', 'text': 'Audio and photo received.'}]},
            {'id': 'alternative-reply', 'parent_id': 'msg1', 'kind': 'message',
             'role': 'assistant', 'parts': [{'type': 'text', 'text': 'Alternative branch.'}]},
        ],
        'active_head': 'main-reply',
        'assets': [
            {'sha256': image_id, 'media_type': 'image/png'},
            {'sha256': audio_id, 'media_type': 'audio/wav'},
        ],
    }
    return h, {image_id: png, audio_id: wav}


def setup_source(root, h=None, assets=None):
    h0, a0 = fixture()
    h = h if h is not None else h0
    assets = assets if assets is not None else a0
    src = root / 'history.json'
    src.write_bytes(canonical(h))
    directory = root / 'assets'
    directory.mkdir(exist_ok=True)
    for sha, payload in assets.items():
        (directory / sha).write_bytes(payload)
    return src, directory


class StructuredHistoryTests(unittest.TestCase):
    def test_image_audio_tool_result_and_forks_preserved_byte_for_byte(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            src, assets_dir = setup_source(root)
            result = pack_history(src, assets_dir, root / 'archive.owlpack')
            self.assertEqual(result['event_types'], {
                'message': 3, 'tool_call': 1, 'tool_result': 1})
            self.assertEqual(result['branches'], 1)
            self.assertEqual(result['binary_assets'], 2)
            self.assertEqual(result['tool_calls_executed'], 0)
            self.assertFalse(result['origin_authenticated'])
            history, recovered, receipt = inspect_history(root / 'archive.owlpack')
            expect, original_assets = fixture()
            self.assertEqual(history, expect)
            self.assertEqual(recovered, original_assets)
            self.assertEqual(history['events'][0]['parts'][1]['sha256'], expect['assets'][0]['sha256'])
            self.assertEqual(history['events'][0]['parts'][3]['sha256'], expect['assets'][1]['sha256'])
            self.assertEqual(history['events'][1]['arguments']['command'],
                             'touch ' + SENTINEL)
            unpacked, binary, _ = unpack_bundle(root / 'archive.owlpack')
            self.assertEqual(unpacked['messages'], [])
            self.assertEqual(unpacked['tool_events'], [])
            self.assertEqual(len(binary), 3)
            result = extract_history(root / 'archive.owlpack', root / 'extracted')
            self.assertEqual(result['status'], 'structured_history_extracted')
            self.assertEqual((root / 'extracted' / 'history.json').read_bytes(), src.read_bytes())
            for sha, expected in original_assets.items():
                self.assertEqual((root / 'extracted' / 'assets' / sha).read_bytes(), expected)
                self.assertEqual((root / 'extracted' / 'assets' / sha).stat().st_mode & 0o077, 0)
            self.assertEqual((root / 'archive.owlpack').stat().st_mode & 0o077, 0)
            self.assertFalse((root / SENTINEL).exists())

    def test_opaque_multimedia_must_not_become_text_only_provider_request(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, assets_dir = setup_source(root)
            pack_history(source, assets_dir, root / 'archive.owlpack')
            archive, _, _ = unpack_bundle(root / 'archive.owlpack')
            for provider, model in (('openai', 'fixture-model'),
                                    ('openrouter', 'fixture/model'),
                                    ('anthropic', 'fixture-model'),
                                    ('gemini', 'fixture-model')):
                with self.subTest(provider=provider), self.assertRaisesRegex(
                        ValueError, 'tool events and attachments'):
                    build_request(archive, provider, model)

    def test_orphaned_and_duplicated_tool_calls_and_results_fail(self):
        variants = []
        h, _ = fixture()
        x = copy.deepcopy(h)
        x['events'][2]['call_id'] = 'not-existing'
        variants.append(x)
        x = copy.deepcopy(h)
        x['events'].append({'id': 'another-result', 'parent_id': 'main-reply',
                            'kind': 'tool_result', 'call_id': 'call-1',
                            'status': 'completed', 'output': {'data': 'duplicate'}})
        variants.append(x)
        x = copy.deepcopy(h)
        x['events'][2]['parent_id'] = 'msg1'
        variants.append(x)
        for history in variants:
            with self.subTest(history=history), self.assertRaises(ValueError):
                validate_history(history)

    def test_forged_branches_missing_parents_and_unknown_fields_fail(self):
        variants = []
        h, _ = fixture()
        x = copy.deepcopy(h)
        x['events'][4]['parent_id'] = 'not-existing'
        variants.append(x)
        x = copy.deepcopy(h)
        x['events'][4]['id'] = 'main-reply'
        variants.append(x)
        x = copy.deepcopy(h)
        x['events'][4]['parent_id'] = None
        variants.append(x)
        x = copy.deepcopy(h)
        x['events'][4]['parent_id'] = 'alternative-reply'
        variants.append(x)
        x = copy.deepcopy(h)
        x['active_head'] = 'missing-node'
        variants.append(x)
        x = copy.deepcopy(h)
        x['events'][1]['execute_immediately'] = True
        variants.append(x)
        x = copy.deepcopy(h)
        x['events'][0]['parts'][0]['file_url'] = 'https://not-allowed.invalid'
        variants.append(x)
        for history in variants:
            with self.subTest(history=history), self.assertRaises(ValueError):
                validate_history(history)

    def test_missing_or_unreferenced_assets_and_symlink_source_fail(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            history, originals = fixture()
            source, folder_assets = setup_source(root, history)
            one = history['assets'][0]['sha256']
            (folder_assets / one).unlink()
            with self.assertRaisesRegex(ValueError, 'missing or unsafe'):
                pack_history(source, folder_assets, root / 'should-not-exist.owlpack')
            (folder_assets / one).symlink_to(root / 'history.json')
            with self.assertRaisesRegex(ValueError, 'missing or unsafe'):
                pack_history(source, folder_assets, root / 'should-not-exist.owlpack')
            self.assertFalse((root / 'should-not-exist.owlpack').exists())
            wrong = copy.deepcopy(history)
            wrong['events'][0]['parts'] = [{'type': 'text', 'text': 'No assets linked'}]
            with self.assertRaisesRegex(ValueError, 'unreferenced'):
                validate_history(wrong)

    def test_corrupted_binary_bundle_and_existing_destination_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, assets_dir = setup_source(root)
            archive = root / 'archive.owlpack'
            pack_history(source, assets_dir, archive)
            with self.assertRaises(FileExistsError):
                pack_history(source, assets_dir, archive)
            self.assertEqual(inspect_history(archive)[0]['active_head'], 'main-reply')
            bytes_before = archive.read_bytes()
            archive.write_bytes(bytes_before + b'evil appended bytes')
            with self.assertRaises(ValueError):
                inspect_history(archive)
            archive.write_bytes(bytes_before)
            extracted = root / 'extracted'
            extract_history(archive, extracted)
            with self.assertRaises(FileExistsError):
                extract_history(archive, extracted)

    def test_cli_emits_metadata_only_and_no_tool_execution(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source, assets_dir = setup_source(root)
            commands = [
                CLI + ['pack', str(source), str(assets_dir), str(root / 'archive.owlpack')],
                CLI + ['verify', str(root / 'archive.owlpack')],
                CLI + ['extract', str(root / 'archive.owlpack'), str(root / 'extracted')],
            ]
            for cmd in commands:
                env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
                result = subprocess.run(cmd, capture_output=True, text=True, cwd=root, env=env)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn(SENTINEL, result.stdout + result.stderr)
                response = json.loads(result.stdout)
                self.assertFalse(response['network_permitted'])
                self.assertEqual(response['tool_calls_executed'], 0)
            self.assertFalse((root / SENTINEL).exists())


if __name__ == '__main__':
    unittest.main()
