"""Synthetic offline cross-provider wire interchange, never live account export."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workledger.assets import unpack_bundle
from workledger.interop_cli import import_to_directory, verify_directory
from workledger.vendor_requests import build_request, append_supplied_response
from workledger.wire_interop import import_wire, capabilities

SECRET = 'SYNTHETIC_PRIVATE_CONTENT_SENTINEL'
P = [sys.executable, '-m', 'workledger.interop_cli']


def fixtures():
    return {
        'openai': {'model': 'mock-only', 'messages': [
            {'role': 'system', 'content': 'Be exact'},
            {'role': 'user', 'content': SECRET},
            {'role': 'assistant', 'content': 'Synthetic response'}]},
        'openrouter': {'model': 'mock/only', 'messages': [
            {'role': 'system', 'content': 'Be exact'},
            {'role': 'user', 'content': SECRET},
            {'role': 'assistant', 'content': 'Synthetic response'}]},
        'anthropic': {'model': 'mock-only', 'max_tokens': 123, 'system': 'Be exact',
            'messages': [
                {'role': 'user', 'content': [{'type': 'text', 'text': SECRET}]},
                {'role': 'assistant', 'content': 'Synthetic response'}]},
        'gemini': {'model': 'mock-only', 'systemInstruction': {'parts': [{'text': 'Be exact'}]},
            'contents': [
                {'role': 'user', 'parts': [{'text': SECRET}]},
                {'role': 'model', 'parts': [{'text': 'Synthetic response'}]}]},
    }


class WireAdapterTests(unittest.TestCase):
    def test_four_sources_produce_equivalent_history_and_loss_report(self):
        expected = None
        for provider, source in fixtures().items():
            with self.subTest(provider=provider):
                envelope, report = import_wire(provider, source, 'Continue synthetic task')
                if expected is None:
                    expected = envelope['messages']
                self.assertEqual(envelope['messages'], expected)
                self.assertEqual(envelope['goal'], 'Continue synthetic task')
                self.assertFalse(report['consumer_account_migration'])
                self.assertFalse(report['native_memory_migration'])
                self.assertTrue(report['message_text_preserved'])
                self.assertNotIn(SECRET, json.dumps(report))
                self.assertFalse(report['network_permitted'])

    def test_provider_a_to_owl_to_provider_b_without_network(self):
        expected = fixtures()['openai']['messages']
        for source_provider, source in fixtures().items():
            envelope, _ = import_wire(source_provider, source, 'Continue synthetic task')
            for target in ('openai', 'openrouter', 'anthropic', 'gemini'):
                with self.subTest(source=source_provider, target=target):
                    request = build_request(envelope, target, 'fixture-model')
                    self.assertFalse(request['network_permitted'])
                    self.assertFalse(request['tool_replay_permitted'])
                    body = request['body']
                    self.assertNotIn('api_key', json.dumps(body))
                    if target in ('openai', 'openrouter'):
                        self.assertEqual(body['messages'][:3], expected)
                    elif target == 'anthropic':
                        self.assertEqual(body['system'], 'Be exact')
                        self.assertEqual(body['messages'][:2], expected[1:])
                    else:
                        self.assertEqual(body['systemInstruction']['parts'], [{'text': 'Be exact'}])
                        self.assertEqual(body['contents'][0]['parts'], [{'text': SECRET}])

    def test_supplied_synthetic_model_response_can_be_continued_in_second_provider(self):
        envelope, _ = import_wire('openrouter', fixtures()['openrouter'], 'Continue')
        fake = {'choices': [{'finish_reason': 'stop',
                 'message': {'role': 'assistant', 'content': 'Synthetic model output'}}]}
        continued = append_supplied_response(envelope, 'openrouter', fake)
        self.assertEqual(continued['envelope']['messages'][-1]['content'], 'Synthetic model output')
        second = build_request(continued['envelope'], 'gemini', 'fixture-model')
        self.assertEqual(second['body']['contents'][-2]['parts'][0]['text'], 'Synthetic model output')
        self.assertEqual(continued['receipt']['provenance'], 'supplied-response-unverified')

    def test_rejects_tools_structured_content_and_extra_semantic_fields(self):
        bad = {
            'openai': [
                {'messages': [{'role': 'tool', 'content': SECRET}]},
                {'messages': [{'role': 'assistant', 'content': SECRET, 'tool_calls': [{'id': 'x'}]}]},
                {'messages': [{'role': 'user', 'content': [{'type': 'image_url'}]}]},
                {'messages': [{'role': 'assistant', 'content': SECRET, 'refusal': 'blocked'}]},
            ],
            'openrouter': [
                {'messages': [{'role': 'assistant', 'content': SECRET, 'reasoning': 'private'}]},
                {'messages': [{'role': 'user', 'content': SECRET, 'name': 'tool'}]},
            ],
            'anthropic': [
                {'messages': [{'role': 'assistant', 'content': [{'type': 'tool_use', 'id': 'x', 'name': 'sh'}]}]},
                {'messages': [{'role': 'user', 'content': [{'type': 'text', 'text': SECRET}, {'type': 'text', 'text': 'more'}]}]},
                {'messages': [{'role': 'assistant', 'content': SECRET, 'tool_calls': []}]},
            ],
            'gemini': [
                {'contents': [{'role': 'function', 'parts': [{'text': SECRET}]}]},
                {'contents': [{'role': 'user', 'parts': [{'functionCall': {'name': 'sh'}}]}]},
                {'contents': [{'role': 'user', 'parts': [{'text': SECRET}, {'text': 'second'}]}]},
            ],
        }
        for provider, cases in bad.items():
            for record in cases:
                with self.subTest(provider=provider, record=record):
                    with self.assertRaises(ValueError):
                        import_wire(provider, record, 'Goal')

    def test_capabilities_are_explicit_and_do_not_claim_native_exports(self):
        caps = capabilities()
        self.assertEqual({a['provider'] for a in caps['adapters']},
                         {'openai', 'openrouter', 'anthropic', 'gemini'})
        self.assertTrue(all(not a['consumer_account_export'] for a in caps['adapters']))
        self.assertFalse(caps['network_permitted'])

    def test_cli_import_and_projection_in_private_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'provider.json'
            source.write_text(json.dumps(fixtures()['anthropic']))
            output = root / 'out'
            done = subprocess.run(P + ['import-wire', 'anthropic', str(source),
                                       'Synthetic goal', str(output)],
                                  capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertNotIn(SECRET, done.stdout)
            self.assertTrue((output / 'READY.json').is_file())
            self.assertEqual((output / 'context.owlpack').stat().st_mode & 0o077, 0)
            env, assets, _ = unpack_bundle(output / 'context.owlpack')
            self.assertFalse(assets)
            self.assertEqual(env['messages'][1]['content'], SECRET)
            report = json.loads((output / 'loss-report.json').read_text())
            self.assertNotIn(SECRET, json.dumps(report))
            request = root / 'outgoing.json'
            projected = subprocess.run(P + ['project', 'gemini',
                                     str(output / 'context.owlpack'),
                                     'fixture-model', str(request)],
                                    capture_output=True, text=True)
            self.assertEqual(projected.returncode, 0, projected.stderr)
            self.assertFalse(json.loads(request.read_text())['network_permitted'])
            self.assertNotIn(SECRET, projected.stdout)
            repeated = subprocess.run(P + ['import-wire', 'anthropic', str(source),
                                         'Synthetic goal', str(output)],
                                      capture_output=True, text=True)
            self.assertNotEqual(repeated.returncode, 0)
            self.assertTrue((output / 'context.owlpack').exists())

    def test_verify_detects_corrupt_archive_missing_and_tampered_report(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'fixture.json'
            source.write_text(json.dumps(fixtures()['gemini']))
            output = root / 'imported'
            import_to_directory('gemini', source, 'Synthetic goal', output)
            self.assertEqual(verify_directory(output)['message_count'], 3)
            archive = output / 'context.owlpack'
            original = archive.read_bytes()
            archive.write_bytes(original + b'tampered')
            with self.assertRaisesRegex(ValueError, 'archive digest mismatch'):
                verify_directory(output)
            archive.write_bytes(original)
            loss = output / 'loss-report.json'
            report_original = loss.read_bytes()
            loss.write_bytes(report_original + b' ')
            with self.assertRaisesRegex(ValueError, 'loss report digest mismatch'):
                verify_directory(output)
            loss.write_bytes(report_original)
            (output / 'READY.json').unlink()
            with self.assertRaisesRegex(ValueError, 'missing or unexpected'):
                verify_directory(output)

    def test_verify_rejects_extra_file_and_symlink_substitution(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'fixture.json'
            source.write_text(json.dumps(fixtures()['anthropic']))
            output = root / 'imported'
            import_to_directory('anthropic', source, 'Synthetic goal', output)
            extra = output / 'unexpected.txt'
            extra.write_text('synthetic')
            with self.assertRaisesRegex(ValueError, 'missing or unexpected'):
                verify_directory(output)
            extra.unlink()
            archive = output / 'context.owlpack'
            moved = root / 'saved.owlpack'
            archive.rename(moved)
            archive.symlink_to(moved)
            with self.assertRaisesRegex(ValueError, 'missing or unsafe'):
                verify_directory(output)

    def test_verify_cli_metadata_only(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / 'fixture.json'
            source.write_text(json.dumps(fixtures()['openai']))
            output = root / 'imported'
            import_to_directory('openai', source, 'Synthetic goal', output)
            completed = subprocess.run(P + ['verify', str(output)],
                                       capture_output=True, text=True)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            data = json.loads(completed.stdout)
            self.assertEqual(data['message_count'], 3)
            self.assertFalse(data['authenticity_verified'])
            self.assertNotIn(SECRET, completed.stdout + completed.stderr)

    def test_cli_rejects_unsafe_input_without_publishing(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / 'bad.json'
            path.write_text(json.dumps({'messages': [
                {'role': 'assistant', 'content': SECRET, 'tool_calls': [{'id': 'x'}]}]}))
            result = subprocess.run(P + ['import-wire', 'openai', str(path),
                                       'Goal', str(root / 'output')], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((root / 'output').exists())
            self.assertFalse(list(root.glob('.owl-interop-*')))


if __name__ == '__main__':
    unittest.main()
