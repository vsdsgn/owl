"""Provider-neutral verified, offline OWL A -> B -> C handoff."""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

from workledger.assets import pack_bundle, unpack_bundle
from workledger.bridge import prepare, verify_prepared, accept, verify_accepted
from workledger.portable import canonical

CLI = [sys.executable, '-m', 'workledger.bridge_cli']
PRIVATE = 'SYNTHETIC_PRIVATE_TEXT_NO_LEAK'
MODELS = {'openai': 'fixture-openai', 'openrouter': 'fixture/openrouter',
          'anthropic': 'fixture-anthropic', 'gemini': 'fixture-gemini'}


def source():
    return {'schema': 'owl-context-envelope-1', 'goal': 'Continue synthetic work',
            'source': 'bridge-fixture',
            'messages': [
                {'role': 'system', 'content': 'Synthetic instruction'},
                {'role': 'user', 'content': PRIVATE},
                {'role': 'assistant', 'content': 'Synthetic previous reply'}],
            'tool_events': [], 'attachments': []}


def response(provider, text):
    if provider in ('openai', 'openrouter'):
        return {'choices': [{'finish_reason': 'stop',
                  'message': {'role': 'assistant', 'content': text}}]}
    if provider == 'anthropic':
        return {'content': [{'type': 'text', 'text': text}], 'stop_reason': 'end_turn'}
    return {'candidates': [{'finishReason': 'STOP', 'content': {
        'role': 'model', 'parts': [{'text': text}]}}]}


def write_source(root, obj=None):
    path = root / 'source.owlpack'
    pack_bundle(obj if obj is not None else source(), {}, path)
    return path


def write_response(root, provider, text):
    p = root / 'provided-response.json'
    p.write_bytes(canonical(response(provider, text)))
    return p


class UniversalBridgeTests(unittest.TestCase):
    def test_all_sixteen_two_model_paths_and_return_to_owl(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            initial = write_source(root)
            for src in MODELS:
                target = root / ('source-' + src)
                one = prepare(initial, src, MODELS[src], target, max_output_tokens=32)
                self.assertEqual(one['provider_calls_made'], 0)
                env, receipt, request = verify_prepared(target)
                self.assertEqual(env, source())
                self.assertFalse(request['network_permitted'])
                response_file = write_response(root, src, 'First response from ' + src)
                first = root / ('first-' + src)
                accept(target, response_file, first)
                continued, verified = verify_accepted(first)
                self.assertEqual(verified['message_count'], 5)
                self.assertEqual(continued['messages'][-1]['content'], 'First response from ' + src)
                for dst in MODELS:
                    with self.subTest(src=src, dst=dst):
                        next_dir = root / ('second-' + src + '-' + dst)
                        prepare(first / 'context.owlpack', dst, MODELS[dst], next_dir)
                        second_env, _, req = verify_prepared(next_dir)
                        self.assertEqual(second_env['messages'][-1]['content'],
                                         'First response from ' + src)
                        self.assertIn('First response from ' + src, json.dumps(req['body']))
                        resp = write_response(root, dst, 'Second answer from ' + dst)
                        finished_dir = root / ('third-' + src + '-' + dst)
                        accept(next_dir, resp, finished_dir)
                        final, report = verify_accepted(finished_dir)
                        self.assertEqual(len(final['messages']), 7)
                        self.assertEqual(final['messages'][-1]['content'],
                                         'Second answer from ' + dst)
                        self.assertFalse(report['origin_authenticated'])
                        self.assertFalse(report['network_permitted'])

    def test_explicit_reasoning_loss_and_no_silent_text_drop(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            s = write_source(root)
            prepare(s, 'openrouter', MODELS['openrouter'], root / 'prepared')
            r = response('openrouter', 'Synthetic visible answer')
            r['choices'][0]['message']['reasoning_details'] = [
                {'type': 'reasoning.text', 'text': 'PRIVATE_INTERNAL_SYNTHETIC'}]
            supplied = root / 'response.json'
            supplied.write_bytes(canonical(r))
            with self.assertRaisesRegex(ValueError, 'allow_reasoning_loss'):
                accept(root / 'prepared', supplied, root / 'refused')
            self.assertFalse((root / 'refused').exists())
            accepted = root / 'accepted'
            value = accept(root / 'prepared', supplied, accepted,
                           allow_reasoning_loss=True)
            self.assertEqual(value['hidden_reasoning_fields_dropped'], ['reasoning_details'])
            result, receipt = verify_accepted(accepted)
            self.assertEqual(result['messages'][-1]['content'], 'Synthetic visible answer')
            self.assertNotIn('PRIVATE_INTERNAL_SYNTHETIC',
                             (accepted / 'loss-report.json').read_text())
            self.assertIn('reasoning_details', receipt['hidden_reasoning_fields_dropped'])

    def test_pretty_printed_caller_supplied_response_supported(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            write_source(root)
            prepare(root / 'source.owlpack', 'anthropic',
                    MODELS['anthropic'], root / 'prepared')
            supplied = root / 'response.json'
            supplied.write_text(json.dumps(response('anthropic', 'Multiline synthetic'),
                                           indent=2), encoding='utf-8')
            accept(root / 'prepared', supplied, root / 'accepted')
            env, _ = verify_accepted(root / 'accepted')
            self.assertEqual(env['messages'][-1]['content'], 'Multiline synthetic')

    def test_corrupt_package_and_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            s = write_source(root)
            prepare(s, 'openai', MODELS['openai'], root / 'prepared')
            request_path = root / 'prepared' / 'request.json'
            before = request_path.read_bytes()
            request_path.write_bytes(before + b' ')
            with self.assertRaises(ValueError):
                verify_prepared(root / 'prepared')
            request_path.write_bytes(before)
            self.assertEqual(verify_prepared(root / 'prepared')[0], source())
            response_file = write_response(root, 'openai', 'Synthetic reply')
            accept(root / 'prepared', response_file, root / 'accepted')
            archive = root / 'accepted' / 'context.owlpack'
            original = archive.read_bytes()
            archive.write_bytes(original + b'corruption')
            with self.assertRaises(ValueError):
                verify_accepted(root / 'accepted')
            archive.write_bytes(original)
            archive.rename(root / 'saved.owlpack')
            archive.symlink_to(root / 'saved.owlpack')
            with self.assertRaises(ValueError):
                verify_accepted(root / 'accepted')

    def test_prepare_captures_exact_source_before_concurrent_mutation(self):
        from workledger import bridge
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source_path = write_source(root)
            original_bytes = source_path.read_bytes()
            original_verify = bridge._archive_from_bytes
            seen = []

            def mutate_after_capture(raw):
                self.assertEqual(raw, original_bytes)
                source_path.write_bytes(b'UNTRUSTED_CHANGED_SOURCE_AFTER_CAPTURE')
                seen.append(True)
                return original_verify(raw)

            with patch('workledger.bridge._archive_from_bytes',
                       side_effect=mutate_after_capture):
                prepare(source_path, 'openai', MODELS['openai'], root/'prepared')
            self.assertTrue(seen)
            self.assertEqual((root/'prepared'/'source.owlpack').read_bytes(),
                             original_bytes)
            self.assertEqual(verify_prepared(root/'prepared')[0], source())

    def test_accept_uses_verified_prepared_snapshot_despite_late_mutation(self):
        from workledger import bridge
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            write_source(root)
            prepared = root/'prepared'
            prepare(root/'source.owlpack', 'openai', MODELS['openai'], prepared)
            original_source = (prepared/'source.owlpack').read_bytes()
            original_request = (prepared/'request.json').read_bytes()
            supplied = write_response(root, 'openai', 'SNAPSHOT_SAFE_REPLY')
            original_append = bridge.append_with_declared_loss
            seen = []

            def mutate_after_validation(*args, **kwargs):
                # The response parser runs after a verified snapshot was
                # captured, but before accepted files are published.
                (prepared/'source.owlpack').write_bytes(b'CHANGED_SOURCE')
                (prepared/'request.json').write_bytes(b'CHANGED_REQUEST')
                seen.append(True)
                return original_append(*args, **kwargs)

            with patch('workledger.bridge.append_with_declared_loss',
                       side_effect=mutate_after_validation):
                accept(prepared, supplied, root/'accepted')
            self.assertTrue(seen)
            accepted = root/'accepted'
            self.assertEqual((accepted/'source.owlpack').read_bytes(),
                             original_source)
            self.assertEqual((accepted/'request.json').read_bytes(),
                             original_request)
            envelope, receipt = verify_accepted(accepted)
            self.assertEqual(envelope['messages'][-1]['content'],
                             'SNAPSHOT_SAFE_REPLY')
            self.assertFalse(receipt['network_permitted'])

    def test_input_with_user_tail_preserves_exact_goal_sent_to_first_provider(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            obj = source()
            obj['messages'].pop()
            write_source(root, obj)
            prepare(root / 'source.owlpack', 'openai', MODELS['openai'],
                    root / 'prepared')
            _, _, request = verify_prepared(root / 'prepared')
            sent_user = request['body']['messages'][-1]['content']
            self.assertIn('Continue this OWL task:', sent_user)
            supplied = write_response(root, 'openai', 'Synthetic reply')
            accept(root / 'prepared', supplied, root / 'accepted')
            result, _ = verify_accepted(root / 'accepted')
            self.assertEqual(result['messages'][-2]['content'], sent_user)
            prepare(root / 'accepted' / 'context.owlpack', 'anthropic',
                    MODELS['anthropic'], root / 'next')
            _, _, later_request = verify_prepared(root / 'next')
            self.assertEqual(later_request['body']['messages'][0]['content'],
                             sent_user)

    def test_existing_destinations_never_overwritten_and_cli_metadata_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            write_source(root)
            first = subprocess.run(CLI + ['prepare', str(root / 'source.owlpack'),
                         'gemini', MODELS['gemini'], str(root / 'prepared')],
                                   capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            second = subprocess.run(CLI + ['verify-prepared', str(root / 'prepared')],
                                    capture_output=True, text=True)
            self.assertEqual(second.returncode, 0, second.stderr)
            supplied = write_response(root, 'gemini', 'Synthetic reply')
            third = subprocess.run(CLI + ['accept', str(root / 'prepared'),
                                    str(supplied), str(root / 'accepted')],
                                   capture_output=True, text=True)
            self.assertEqual(third.returncode, 0, third.stderr)
            fourth = subprocess.run(CLI + ['verify-accepted', str(root / 'accepted')],
                                    capture_output=True, text=True)
            self.assertEqual(fourth.returncode, 0, fourth.stderr)
            for run in (first, second, third, fourth):
                self.assertNotIn(PRIVATE, run.stdout + run.stderr)
                self.assertFalse(json.loads(run.stdout)['network_permitted'])
            with self.assertRaises(FileExistsError):
                prepare(root / 'source.owlpack', 'gemini', MODELS['gemini'],
                        root / 'prepared')
            with self.assertRaises(FileExistsError):
                accept(root / 'prepared', supplied, root / 'accepted')
            self.assertTrue((root / 'accepted' / 'READY.json').is_file())


if __name__ == '__main__':
    unittest.main()
