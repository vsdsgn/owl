"""Strict loss-consent release gate: no silent metadata or goal downgrades."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_router import GOAL, fixtures
from workledger.router import route, verify

CLI = [sys.executable, '-m', 'workledger.route_cli']


class RouteConsentTests(unittest.TestCase):
    def test_unacknowledged_loss_refused_without_writing(self):
        scenarios = [
            ('moirai-chat', 'owlpack', None, ['source-model']),
            ('moirai-chat', 'moirai-chat', 'fixture/model',
             ['source-model', 'target-goal']),
            ('codex-jsonl', 'owlpack', None, ['source-metadata']),
            ('claude-code-jsonl', 'request-openai', 'fixture-model',
             ['source-metadata']),
            ('opencode-export', 'owlpack', None, ['source-metadata']),
        ]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source_paths = fixtures(root)
            for idx, (source, target, model, required) in enumerate(scenarios):
                with self.subTest(source=source, target=target):
                    output = root / ('scenario-' + str(idx))
                    with self.assertRaisesRegex(ValueError, 'loss acknowledgment required'):
                        route(source, source_paths[source], GOAL,
                              target, output, model=model)
                    self.assertFalse(output.exists())
                    complete = route(source, source_paths[source], GOAL,
                                     target, output, model=model, allow_loss=required)
                    self.assertEqual(complete['acknowledged_losses'], sorted(required))
                    self.assertEqual(verify(output)['status'], 'verified')
                    report = json.loads((output / 'loss-report.json').read_text())
                    policy = report['loss_policy']
                    self.assertEqual(policy['required_acknowledgements'], sorted(required))
                    self.assertFalse(policy['unacknowledged_losses'])
                    self.assertFalse(policy['native_resume_proven'])

    def test_source_controls_require_separate_explicit_consent(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            sources = fixtures(root)
            wire = sources['wire-openai']
            record = json.loads(wire.read_text())
            record['model'] = 'fake-upstream'
            record['temperature'] = 0.3
            wire.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, 'source-controls'):
                route('wire-openai', wire, GOAL, 'request-anthropic',
                      root / 'blocked', model='fixture-sonnet')
            self.assertFalse((root / 'blocked').exists())
            route('wire-openai', wire, GOAL, 'request-anthropic',
                  root / 'approved', model='fixture-sonnet',
                  allow_loss=['source-controls'])
            self.assertEqual(verify(root / 'approved')['status'], 'verified')
            receipt = json.loads((root / 'approved' / 'loss-report.json').read_text())
            self.assertEqual(
                receipt['source_loss_receipt']['unpreserved_control_fields'],
                ['model', 'temperature'])

    def test_reject_invalid_or_incomplete_allowances(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            paths = fixtures(root)
            for allowance in (['none'], 'source-model', ['source-model', 5], None):
                with self.subTest(allowance=allowance), self.assertRaises(ValueError):
                    route('moirai-chat', paths['moirai-chat'], GOAL,
                          'owlpack', root / 'nope', allow_loss=allowance)
                self.assertFalse((root / 'nope').exists())
            with self.assertRaisesRegex(ValueError, 'target-goal'):
                route('moirai-chat', paths['moirai-chat'], GOAL,
                      'moirai-chat', root / 'partial',
                      model='m', allow_loss=['source-model'])
            self.assertFalse((root / 'partial').exists())

    def test_receipt_policy_is_integrity_checked(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = fixtures(root)['moirai-chat']
            destination = root / 'out'
            route('moirai-chat', source, GOAL, 'owlpack', destination,
                  allow_loss=['source-model'])
            self.assertEqual(verify(destination)['status'], 'verified')
            report_file = destination / 'loss-report.json'
            report = json.loads(report_file.read_text())
            report['loss_policy']['allowed_acknowledgements'] = []
            report_file.write_text(json.dumps(report))
            with self.assertRaises(ValueError):
                verify(destination)

    def test_resealed_false_target_receipt_is_refused(self):
        from workledger.portable import canonical, digest
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = fixtures(root)['owlpack']
            destination = root / 'output'
            route('owlpack', source, GOAL, 'request-openai', destination,
                  model='fake-model')
            self.assertEqual(verify(destination)['status'], 'verified')
            report_file = destination / 'loss-report.json'
            report = json.loads(report_file.read_text())
            report['target_loss_receipt']['text_preserved_in_request'] = False
            receipt_bytes = canonical(report)
            report_file.write_bytes(receipt_bytes)
            ready_file = destination / 'READY.json'
            ready = json.loads(ready_file.read_text())
            ready['files']['loss-report.json'] = digest(receipt_bytes)
            ready_file.write_bytes(canonical(ready))
            with self.assertRaisesRegex(ValueError, 'provider receipt mismatch'):
                verify(destination)

    def test_original_source_is_preserved_and_revalidated(self):
        from workledger.portable import canonical, digest
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            original = fixtures(root)['moirai-chat']
            destination = root / 'evidence'
            route('moirai-chat', original, GOAL, 'owlpack', destination,
                  allow_loss=['source-model'])
            evidence = destination / 'source.original'
            self.assertEqual(evidence.read_bytes(), original.read_bytes())
            self.assertEqual(evidence.stat().st_mode & 0o077, 0)
            self.assertEqual(verify(destination)['status'], 'verified')
            # Re-sealing a modified original file cannot fabricate matching
            # source evidence while keeping the unchanged OWL envelope.
            modified = json.loads(evidence.read_text())
            modified['messages'][0]['content'] = 'SYNTHETIC DIFFERENT TEXT'
            raw = canonical(modified)
            evidence.write_bytes(raw)
            loss_file = destination / 'loss-report.json'
            receipt = json.loads(loss_file.read_text())
            receipt['source_bytes_sha256'] = digest(raw)
            report_bytes = canonical(receipt)
            loss_file.write_bytes(report_bytes)
            marker_file = destination / 'READY.json'
            marker = json.loads(marker_file.read_text())
            marker['files']['source.original'] = digest(raw)
            marker['files']['loss-report.json'] = digest(report_bytes)
            marker_file.write_bytes(canonical(marker))
            with self.assertRaisesRegex(ValueError, 'source evidence does not reproduce'):
                verify(destination)

    def test_cli_requires_user_acknowledgement(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = fixtures(root)['moirai-chat']
            first = subprocess.run(CLI + ['convert', 'moirai-chat', str(source),
                GOAL, 'owlpack', str(root / 'refused')],
                capture_output=True, text=True)
            self.assertNotEqual(first.returncode, 0)
            self.assertIn('source-model', first.stderr)
            self.assertFalse((root / 'refused').exists())
            accepted = subprocess.run(CLI + ['convert', 'moirai-chat', str(source),
                GOAL, 'owlpack', str(root / 'accepted'), '--allow-loss', 'source-model'],
                capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(accepted.stdout)['acknowledged_losses'],
                             ['source-model'])
            inspected = subprocess.run(CLI + ['verify', str(root / 'accepted')],
                                      capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(inspected.stdout)['status'], 'verified')


if __name__ == '__main__':
    unittest.main()
