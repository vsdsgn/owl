"""Offline tests for explicit-loss fixed synthetic marker recovery."""
import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from workledger.assets import unpack_bundle
from workledger.openrouter_probe import ALLOWED_MODEL, dry_run
from workledger.openrouter_shape_recovery import (
    MARKER, project_targets, recover_synthetic_marker, verified_marker_from_shape,
)
from workledger.provider_shape import describe_provider_response

CLI = [sys.executable, '-m', 'workledger.openrouter_shape_recovery_cli']
SECRET = 'SYNTHETIC_UNPORTED_REASONING_DETAILS_DO_NOT_EXPOSE'


def fixture():
    attempt = {
        'state': 'OUTCOME_UNKNOWN_UNTIL_RECONCILED',
        'model': ALLOWED_MODEL,
        'one_post_no_retry': True,
        'max_output_tokens': 48,
        'provider_key_policy': '$50/month, NOT a lifetime cap',
        'request_sha256': dry_run()['request_sha256'],
    }
    response = {
        'model': ALLOWED_MODEL,
        'choices': [{
            'finish_reason': 'stop',
            'message': {
                'role': 'assistant',
                'content': MARKER,
                'reasoning': None,
                'reasoning_details': [{'type': 'reasoning.text', 'text': SECRET}],
                'refusal': None,
            },
        }],
        'usage': {'cost': 0.00002475, 'prompt_tokens': 39, 'completion_tokens': 10},
    }
    return attempt, describe_provider_response(response)


def write(root):
    source = root / 'evidence'
    source.mkdir()
    attempt, shape = fixture()
    (source / 'attempt.json').write_text(json.dumps(attempt))
    (source / 'provider-shape.json').write_text(json.dumps(shape))
    return source


class OpenRouterShapeRecoveryTests(unittest.TestCase):
    def test_known_real_marker_hash_can_be_recovered_only_with_explicit_loss(self):
        attempt, shape = fixture()
        env, receipt = verified_marker_from_shape(attempt, shape)
        self.assertEqual(env['messages'][-1]['content'], MARKER)
        self.assertEqual(len(env['messages']), 3)
        self.assertTrue(receipt['reasoning_details_present_unpreserved'])
        self.assertFalse(receipt['full_response_lossless'])
        self.assertFalse(receipt['raw_response_available'])
        self.assertFalse(receipt['response_origin_cryptographically_authenticated'])
        self.assertNotIn(SECRET, json.dumps(receipt))

    def test_mismatched_marker_or_source_shape_is_never_guessed(self):
        attempt, shape = fixture()
        broken = []
        item = copy.deepcopy(shape); item['assistant_text_sha256'] = '0' * 64; broken.append(item)
        item = copy.deepcopy(shape); item['assistant_text_chars'] += 1; broken.append(item)
        item = copy.deepcopy(shape); item['finish_reason'] = 'length'; broken.append(item)
        item = copy.deepcopy(shape); item['choices_count'] = 2; broken.append(item)
        item = copy.deepcopy(shape); item['message_shape']['tool_calls'] = 'array-nonempty'; broken.append(item)
        item = copy.deepcopy(shape); item['message_shape']['reasoning_details'] = 'array-empty'; broken.append(item)
        item = copy.deepcopy(shape); item['reported_cost_usd'] = 5; broken.append(item)
        item = copy.deepcopy(shape); item['model'] = 'changed-model'; broken.append(item)
        for bad in broken:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                verified_marker_from_shape(attempt, bad)
        attempt['request_sha256'] = '0' * 64
        with self.assertRaises(ValueError):
            verified_marker_from_shape(attempt, shape)

    def test_copies_to_private_verified_owlpack_and_four_inert_requests(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            evidence = write(root)
            result = recover_synthetic_marker(evidence, root / 'recovered')
            self.assertEqual(result['paid_provider_calls_attempted'], 0)
            self.assertTrue(result['reasoning_details_present_unpreserved'])
            env, assets, _ = unpack_bundle(root / 'recovered' / 'context.owlpack')
            self.assertFalse(assets)
            self.assertEqual(env['messages'][-1]['content'], MARKER)
            for f in (root / 'recovered').iterdir():
                self.assertEqual(f.stat().st_mode & 0o077, 0)
            report = (root / 'recovered' / 'loss-report.json').read_text()
            self.assertNotIn(SECRET, report)
            target = root / 'requests'
            projection = project_targets(root / 'recovered' / 'context.owlpack', target)
            self.assertEqual(len(projection['providers']), 4)
            self.assertFalse(projection['network_permitted'])
            for provider in projection['providers']:
                request = json.loads((target / (provider + '.json')).read_text())
                self.assertIn(MARKER, json.dumps(request['body']))
                self.assertFalse(request['network_permitted'])
                self.assertFalse(request['tool_replay_permitted'])
            with self.assertRaises(FileExistsError):
                recover_synthetic_marker(evidence, root / 'recovered')

    def test_rejects_symlink_evidence_and_existing_destinations(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = write(root)
            original = source / 'provider-shape.json'
            original.rename(root / 'shape-backup.json')
            original.symlink_to(root / 'shape-backup.json')
            with self.assertRaisesRegex(ValueError, 'missing or unsafe'):
                recover_synthetic_marker(source, root / 'output')
            original.unlink()
            original.write_bytes((root / 'shape-backup.json').read_bytes())
            linked = root / 'outlink'
            linked.symlink_to(root / 'missing')
            with self.assertRaises(FileExistsError):
                recover_synthetic_marker(source, linked)
            self.assertTrue(linked.is_symlink())
            self.assertFalse((root / 'missing').exists())

    def test_cli_logs_only_metadata_not_synthetic_text(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            src = write(root)
            completed = subprocess.run(CLI + ['recover', str(src), str(root / 'recovered')],
                                       capture_output=True, text=True)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertNotIn(MARKER, completed.stdout + completed.stderr)
            self.assertNotIn(SECRET, completed.stdout + completed.stderr)
            projected = subprocess.run(CLI + ['project-all',
                                              str(root / 'recovered' / 'context.owlpack'),
                                              str(root / 'outgoing')],
                                       capture_output=True, text=True)
            self.assertEqual(projected.returncode, 0, projected.stderr)
            self.assertNotIn(MARKER, projected.stdout + projected.stderr)
            self.assertEqual(len(list((root / 'outgoing').glob('*.json'))), 4)


if __name__ == '__main__':
    unittest.main()
