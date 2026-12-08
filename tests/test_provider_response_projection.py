"""Strict visible-text recovery with explicit privacy/loss agreement; mock only."""
import json
import subprocess
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from workledger.assets import pack_bundle, unpack_bundle
from workledger.openrouter_probe import SYNTHETIC_ENVELOPE
from workledger.provider_response_projection import (
    append_with_declared_loss, project_to_directory,
)
from workledger.vendor_requests import build_request
from workledger.portable import digest, canonical

SENTINEL = 'SYNTHETIC_SECRET_REDACTED_HIDDEN_REASONING'
MARKER = 'OWL_REAL_PROVIDER_HANDOFF_OK'
CLI = [sys.executable, '-m', 'workledger.provider_response_cli']


def response():
    return {
        'id': 'gen-synthetic-only',
        'model': 'google/gemini-3.1-flash-lite',
        'choices': [{
            'finish_reason': 'stop',
            'index': 0,
            'native_finish_reason': 'STOP',
            'message': {
                'role': 'assistant',
                'content': MARKER,
                'reasoning': None,
                'reasoning_details': [{'type': 'reasoning.text', 'text': SENTINEL}],
                'refusal': None,
                'tool_calls': [],
            }
        }],
        'usage': {'prompt_tokens': 39, 'completion_tokens': 10, 'cost': 0.00002475},
    }


class ExplicitLossResponseTests(unittest.TestCase):
    def test_reasoning_requires_explicit_opt_in(self):
        with self.assertRaisesRegex(ValueError, 'explicit allow_reasoning_loss'):
            append_with_declared_loss(SYNTHETIC_ENVELOPE, 'openrouter', response())

    def test_visible_text_preserved_and_reasoning_declared_dropped(self):
        envelope, report = append_with_declared_loss(
            SYNTHETIC_ENVELOPE, 'openrouter', response(), allow_reasoning_loss=True)
        self.assertEqual(envelope['messages'][-1], {'role': 'assistant', 'content': MARKER})
        self.assertEqual(report['hidden_reasoning_field_names_dropped'], ['reasoning_details'])
        self.assertFalse(report['full_response_lossless'])
        self.assertFalse(report['hidden_reasoning_payload_preserved'])
        self.assertFalse(report['source_response_authenticated'])
        self.assertFalse(report['network_permitted'])
        self.assertEqual(report['raw_response_sha256'], digest(canonical(response())))
        self.assertNotIn(SENTINEL, json.dumps(envelope) + json.dumps(report))
        self.assertEqual(len(envelope['messages']), 3)
        for p in ('openai', 'openrouter', 'anthropic', 'gemini'):
            with self.subTest(provider=p):
                request = build_request(envelope, p, 'synthetic-model')
                self.assertIn(MARKER, json.dumps(request['body']))
                self.assertNotIn(SENTINEL, json.dumps(request))
                self.assertFalse(request['tool_replay_permitted'])

    def test_strict_text_only_remains_lossless_and_no_opt_in_needed(self):
        sample = response()
        sample['choices'][0]['message']['reasoning_details'] = []
        envelope, report = append_with_declared_loss(
            SYNTHETIC_ENVELOPE, 'openai', sample)
        self.assertFalse(report['full_response_lossless'])
        self.assertTrue(report['visible_text_lossless'])
        self.assertEqual(report['hidden_reasoning_field_names_dropped'], [])
        self.assertEqual(envelope['messages'][-1]['content'], MARKER)

    def test_malicious_tool_calls_and_refusals_still_rejected(self):
        for field, value in (
            ('tool_calls', [{'id': 'bad', 'function': {'name': 'shell'}}]),
            ('function_call', {'name': 'shell'}),
            ('refusal', 'This was refused'),
            ('audio', {'secret': SENTINEL}),
            ('annotations', [{'secret': SENTINEL}]),
            ('unapproved_hidden_channel', SENTINEL),
        ):
            sample = response()
            sample['choices'][0]['message'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                append_with_declared_loss(
                    SYNTHETIC_ENVELOPE, 'openrouter', sample,
                    allow_reasoning_loss=True)

    def test_reject_nonfinal_or_multichoice_and_wrong_providers(self):
        bad = response(); bad['choices'][0]['finish_reason'] = 'length'
        with self.assertRaises(ValueError):
            append_with_declared_loss(SYNTHETIC_ENVELOPE, 'openrouter', bad,
                                      allow_reasoning_loss=True)
        bad = response(); bad['choices'].append(deepcopy(bad['choices'][0]))
        with self.assertRaises(ValueError):
            append_with_declared_loss(SYNTHETIC_ENVELOPE, 'openrouter', bad,
                                      allow_reasoning_loss=True)
        with self.assertRaises(ValueError):
            append_with_declared_loss(SYNTHETIC_ENVELOPE, 'anthropic', response(),
                                      allow_reasoning_loss=True)

    def test_cli_roundtrip_private_archive_and_four_provider_formats(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            original = root / 'source.owlpack'
            pack_bundle(SYNTHETIC_ENVELOPE, {}, original)
            resp = root / 'response.json'
            resp.write_text(json.dumps(response()))
            target = root / 'converted'
            run = subprocess.run(CLI + [
                'openrouter', str(original), str(resp), str(target),
                '--allow-reasoning-loss'], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertNotIn(MARKER, run.stdout)
            self.assertNotIn(SENTINEL, run.stdout + run.stderr)
            done = json.loads(run.stdout)
            self.assertEqual(done['dropped_hidden_field_names'], ['reasoning_details'])
            output, assets, _ = unpack_bundle(target / 'context.owlpack')
            self.assertFalse(assets)
            self.assertEqual(output['messages'][-1]['content'], MARKER)
            report = json.loads((target / 'loss-report.json').read_text())
            self.assertNotIn(SENTINEL, json.dumps(report))
            self.assertFalse(report['full_response_lossless'])
            self.assertEqual((target / 'context.owlpack').stat().st_mode & 0o077, 0)
            for provider in ('openai', 'openrouter', 'anthropic', 'gemini'):
                self.assertFalse(build_request(output, provider, 'mock')['network_permitted'])

    def test_no_partial_output_on_unsupported_response_or_no_opt_in(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            original = root / 'source.owlpack'
            pack_bundle(SYNTHETIC_ENVELOPE, {}, original)
            inp = root / 'response.json'; inp.write_text(json.dumps(response()))
            output = root / 'not-created'
            with self.assertRaisesRegex(ValueError, 'explicit allow_reasoning_loss'):
                project_to_directory('openrouter', original, inp, output)
            self.assertFalse(output.exists())
            inp.write_text('{"choices": [}')
            with self.assertRaises(ValueError):
                project_to_directory('openrouter', original, inp, output,
                                     allow_reasoning_loss=True)
            self.assertFalse(output.exists())

    def test_never_clobber_an_existing_destination_or_symlink(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            original = root / 'source.owlpack'
            pack_bundle(SYNTHETIC_ENVELOPE, {}, original)
            inp = root / 'response.json'; inp.write_text(json.dumps(response()))
            target = root / 'existing'; target.mkdir()
            marker = target / 'untouched'; marker.write_text('keep')
            with self.assertRaises(FileExistsError):
                project_to_directory('openrouter', original, inp, target,
                                     allow_reasoning_loss=True)
            self.assertEqual(marker.read_text(), 'keep')
            link = root / 'dangling'
            link.symlink_to(root / 'missing')
            with self.assertRaises(FileExistsError):
                project_to_directory('openrouter', original, inp, link,
                                     allow_reasoning_loss=True)
            self.assertTrue(link.is_symlink())
            self.assertFalse((root / 'missing').exists())


if __name__ == '__main__':
    unittest.main()
