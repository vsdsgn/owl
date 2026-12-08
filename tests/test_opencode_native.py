"""OpenCode public JSON export -> safe OWL v2 text projection, synthetic only."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from workledger.assets import MAX_ZIP_BYTES, pack_bundle, unpack_bundle
from workledger.portable import canonical, digest
from workledger.opencode_cli import import_to_directory, verify_directory
from workledger.opencode_native import import_export, read_export
from workledger.vendor_requests import build_request

PRIVATE = 'SYNTHETIC_SECRET_SHOULD_NOT_APPEAR_IN_REPORT'
CLI = [sys.executable, '-m', 'workledger.opencode_cli']


def fixture():
    return {
        'info': {'id': 'ses-synthetic'},
        'messages': [
            {'info': {'id': 'msg-one', 'sessionID': 'ses-synthetic', 'role': 'user'},
             'parts': [{'id': 'part-one', 'sessionID': 'ses-synthetic', 'messageID': 'msg-one',
                        'type': 'text', 'text': PRIVATE}]},
            {'info': {'id': 'msg-two', 'sessionID': 'ses-synthetic', 'role': 'assistant',
                      'parentID': 'msg-one', 'finish': 'stop'},
             'parts': [{'id': 'part-two', 'sessionID': 'ses-synthetic', 'messageID': 'msg-two',
                        'type': 'text', 'text': 'Synthetic reply'}]},
        ]
    }


class OpenCodeNativeTests(unittest.TestCase):
    def test_supported_export_maps_selected_text_and_reports_loss(self):
        envelope, report = import_export(fixture(), 'Continue synthetic project')
        self.assertEqual(envelope['messages'], [
            {'role': 'user', 'content': PRIVATE},
            {'role': 'assistant', 'content': 'Synthetic reply'},
        ])
        self.assertFalse(envelope['tool_events'])
        self.assertFalse(envelope['attachments'])
        self.assertEqual(report['message_count'], 2)
        self.assertFalse(report['full_session_lossless'])
        self.assertFalse(report['agent_state_ported'])
        self.assertNotIn(PRIVATE, json.dumps(report))

    def test_refuses_tool_events_media_reasoning_and_extra_fields(self):
        variants = []
        x = fixture(); x['messages'][1]['parts'] = [{'type': 'tool', 'callID': 'toolcall'}]; variants.append(x)
        x = fixture(); x['messages'][1]['parts'].append({'type': 'text', 'text': 'second'}); variants.append(x)
        x = fixture(); x['messages'][1]['parts'][0]['reasoning'] = 'hidden'; variants.append(x)
        x = fixture(); x['messages'][0]['parts'] = [{'type': 'file', 'url': 'https://example.test'}]; variants.append(x)
        x = fixture(); x['messages'][1]['info']['reasoning'] = 'hidden'; variants.append(x)
        x = fixture(); x['messages'][1]['info']['finish'] = 'tool-calls'; variants.append(x)
        for value in variants:
            with self.subTest(value=value), self.assertRaises(ValueError):
                import_export(value, 'Synthetic')

    def test_lineage_roles_ids_and_sessions_must_be_consistent(self):
        variants = []
        x = fixture(); x['messages'][1]['info']['parentID'] = 'unknown'; variants.append(x)
        x = fixture(); x['messages'][1]['info']['sessionID'] = 'another'; variants.append(x)
        x = fixture(); x['messages'][1]['info']['id'] = 'msg-one'; variants.append(x)
        x = fixture(); x['messages'][1]['parts'][0]['messageID'] = 'wrong'; variants.append(x)
        x = fixture(); x['messages'][1]['info']['role'] = 'tool'; variants.append(x)
        x = fixture(); x['messages'].append(x['messages'][0]); variants.append(x)
        for value in variants:
            with self.subTest(value=value), self.assertRaises(ValueError):
                import_export(value, 'Synthetic')

    def test_private_cli_archive_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'export.json'
            source.write_text(json.dumps(fixture()))
            output = root / 'saved'
            command = CLI + ['import-export', str(source), 'Synthetic goal', str(output)]
            result = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(PRIVATE, result.stdout + result.stderr)
            envelope, assets, _ = unpack_bundle(output / 'context.owlpack')
            self.assertEqual(envelope['messages'][0]['content'], PRIVATE)
            self.assertEqual(assets, {})
            self.assertTrue((output / 'READY.json').is_file())
            report = (output / 'loss-report.json').read_text()
            self.assertNotIn(PRIVATE, report)
            self.assertEqual((output / 'context.owlpack').stat().st_mode & 0o077, 0)
            repeated = subprocess.run(command, capture_output=True, text=True)
            self.assertNotEqual(repeated.returncode, 0)
            self.assertEqual(unpack_bundle(output / 'context.owlpack')[0], envelope)

    def test_opencode_to_all_four_provider_requests_inert(self):
        envelope, report = import_export(fixture(), 'Continue task')
        for provider in ('openai', 'openrouter', 'anthropic', 'gemini'):
            with self.subTest(provider=provider):
                request = build_request(envelope, provider, 'fixture-model')
                self.assertFalse(request['network_permitted'])
                self.assertFalse(request['tool_replay_permitted'])
                raw = json.dumps(request['body'])
                self.assertIn(PRIVATE, raw)
                self.assertNotIn('tool_calls', raw)
                self.assertNotIn('functionCall', raw)
                self.assertFalse(report['agent_state_ported'])

    def test_verifier_detects_tampering_missing_and_substitution(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'export.json'
            source.write_text(json.dumps(fixture()))
            output = root / 'saved'
            import_to_directory(source, 'Synthetic', output)
            self.assertEqual(verify_directory(output)['message_count'], 2)
            archive = output / 'context.owlpack'
            data = archive.read_bytes()
            archive.write_bytes(data + b'corrupt')
            with self.assertRaisesRegex(ValueError, 'archive digest mismatch'):
                verify_directory(output)
            archive.write_bytes(data)
            report = output / 'loss-report.json'
            before = report.read_bytes()
            report.write_bytes(before + b' ')
            with self.assertRaisesRegex(ValueError, 'report digest mismatch'):
                verify_directory(output)
            report.write_bytes(before)
            extra = output / 'untracked.txt'
            extra.write_text('synthetic')
            with self.assertRaisesRegex(ValueError, 'unexpected'):
                verify_directory(output)
            extra.unlink()
            archive.rename(root / 'saved.owlpack')
            archive.symlink_to(root / 'saved.owlpack')
            with self.assertRaisesRegex(ValueError, 'unsafe'):
                verify_directory(output)

    def test_verifier_rejects_oversized_sparse_archive_before_opening(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'export.json'
            source.write_text(json.dumps(fixture()))
            output = root / 'saved'
            import_to_directory(source, 'Synthetic', output)
            archive = output / 'context.owlpack'
            with archive.open('wb') as stream:
                stream.truncate(MAX_ZIP_BYTES + 1)
            original_open = Path.open

            def guard_open(path, *args, **kwargs):
                if path == archive:
                    raise AssertionError('oversized archive was opened for hashing')
                return original_open(path, *args, **kwargs)

            with patch.object(Path, 'open', guard_open):
                with self.assertRaisesRegex(ValueError, 'oversized OpenCode archive'):
                    verify_directory(output)

    def test_verifier_rechecks_semantics_even_with_recalculated_digests(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'export.json'
            source.write_text(json.dumps(fixture()))
            cases = (
                ('assistant-first', lambda env, receipt:
                    env['messages'][0].update(role='assistant')),
                ('blank-text', lambda env, receipt:
                    env['messages'][0].update(content=' ')),
                ('message-extension', lambda env, receipt:
                    env['messages'][0].update(extensions={'unsafe': True})),
                ('report-flag', lambda env, receipt:
                    receipt.update(agent_state_ported=True)),
                ('report-extra', lambda env, receipt:
                    receipt.update(unexpected='value')),
                ('source-hash', lambda env, receipt:
                    receipt.update(source_sha256='not-a-sha256')),
                ('report-count', lambda env, receipt:
                    receipt.update(message_count=200)),
            )
            for name, modify in cases:
                with self.subTest(name=name):
                    output = root / name
                    import_to_directory(source, 'Synthetic', output)
                    archive = output / 'context.owlpack'
                    envelope, assets, _ = unpack_bundle(archive)
                    self.assertEqual(assets, {})
                    receipt_path = output / 'loss-report.json'
                    receipt = json.loads(receipt_path.read_text())
                    modify(envelope, receipt)
                    repacked = root / 'repacked.owlpack'
                    pack_bundle(envelope, {}, repacked)
                    repacked.replace(archive)
                    receipt_bytes = canonical(receipt)
                    receipt_path.write_bytes(receipt_bytes)
                    ready = {
                        'schema': 'owl-opencode-ready-1',
                        'archive_sha256': digest(archive.read_bytes()),
                        'loss_report_sha256': digest(receipt_bytes),
                        'network_permitted': False,
                    }
                    (output / 'READY.json').write_bytes(canonical(ready))
                    with self.assertRaises(ValueError):
                        verify_directory(output)

    def test_verifier_cli_emits_only_metadata(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'export.json'
            source.write_text(json.dumps(fixture()))
            output = root / 'saved'
            import_to_directory(source, 'Synthetic', output)
            result = subprocess.run(CLI + ['verify', str(output)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            meta = json.loads(result.stdout)
            self.assertEqual(meta['status'], 'verified')
            self.assertFalse(meta['complete_agent_state'])
            self.assertFalse(meta['authenticity_verified'])
            self.assertNotIn(PRIVATE, result.stdout + result.stderr)

    def test_malformed_and_symlink_sources_fail_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / 'bad.json'
            path.write_text('{"info":')
            with self.assertRaises(ValueError):
                read_export(path)
            path.write_text(json.dumps(fixture()))
            linked = root / 'linked.json'
            linked.symlink_to(path)
            with self.assertRaisesRegex(ValueError, 'caller-selected'):
                read_export(linked)
            invalid = fixture()
            invalid['messages'][0]['parts'][0]['text'] = ''
            path.write_text(json.dumps(invalid))
            dest = root / 'should-not-exist'
            with self.assertRaises(ValueError):
                import_to_directory(path, 'Synthetic goal', dest)
            self.assertFalse(dest.exists())


if __name__ == '__main__':
    unittest.main()
