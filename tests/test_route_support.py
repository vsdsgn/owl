"""Fail-closed OWL route capabilities and machine-readable pair matrix."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_router import GOAL, fixtures
from workledger.route_support import (
    INPUTS, OUTPUTS, REQUIREMENTS, assess, require_capability, support_matrix,
)
from workledger.router import SOURCES, TARGETS, route

CLI = [sys.executable, '-m', 'workledger.route_cli']


class RouteSupportTests(unittest.TestCase):
    def test_matrix_is_exact_adapter_cross_product_without_native_claims(self):
        matrix = support_matrix()
        self.assertEqual(set(matrix['supported_sources']), set(SOURCES))
        self.assertEqual(set(matrix['supported_destinations']), set(TARGETS))
        self.assertEqual(matrix['declared_routes'], 54)
        self.assertEqual(len(matrix['routes']), 54)
        self.assertEqual(matrix['verified_native_resumes'], 0)
        self.assertEqual(matrix['verified_live_provider_routes'], 0)
        unique = {(r['source_adapter'], r['target_adapter'])
                  for r in matrix['routes']}
        self.assertEqual(len(unique), 54)
        for row in matrix['routes']:
            self.assertTrue(row['can_proceed'])
            self.assertEqual(row['required_capability'], 'offline-text')
            self.assertFalse(row['native_runtime_resume_verified'])
            self.assertFalse(row['live_provider_call_verified'])
            self.assertFalse(row['consumer_account_migration_verified'])
            self.assertFalse(row['target_writes_live_agent_store'])
            self.assertFalse(row['tool_calls_replayed'])
            self.assertEqual(row['verification_basis'], 'synthetic-fixtures-only')

    def test_high_level_capabilities_are_rejected_for_all_pairs(self):
        for src in INPUTS:
            for target in OUTPUTS:
                for required in ('native-resume', 'live-provider', 'consumer-account'):
                    with self.subTest(src=src, target=target, required=required):
                        info = assess(src, target, require=required)
                        self.assertFalse(info['can_proceed'])
                        self.assertTrue(info['refusal_reason'])
                        with self.assertRaisesRegex(ValueError, 'unsupported requested capability'):
                            require_capability(src, target, required)

    def test_refusal_happens_before_reading_input_or_writing_output(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            existing = fixtures(base)['moirai-chat']
            for capability in ('native-resume', 'live-provider', 'consumer-account'):
                for input_path in (existing, base / 'missing.json'):
                    dest = base / ('blocked-' + capability + '-' + input_path.name)
                    with self.subTest(capability=capability, input=input_path):
                        with self.assertRaisesRegex(ValueError, 'unsupported requested capability'):
                            route('moirai-chat', input_path, GOAL, 'request-openai',
                                  dest, model='fixture', required_capability=capability,
                                  allow_loss=['source-model'])
                        self.assertFalse(dest.exists())

    def test_cli_capability_query_and_refused_conversion(self):
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            source = fixtures(base)['moirai-chat']
            a = subprocess.run(CLI + ['matrix'], capture_output=True, text=True, check=True)
            matrix = json.loads(a.stdout)
            self.assertEqual(len(matrix['routes']), 54)
            b = subprocess.run(CLI + ['check', 'moirai-chat', 'request-openai',
                                      '--require', 'native-resume'],
                               capture_output=True, text=True, check=True)
            self.assertFalse(json.loads(b.stdout)['can_proceed'])
            dest = base / 'not-created'
            c = subprocess.run(CLI + [
                'convert', 'moirai-chat', str(source), GOAL,
                'request-openai', str(dest), '--model', 'fixture',
                '--require', 'native-resume', '--allow-loss', 'source-model'
            ], capture_output=True, text=True)
            self.assertNotEqual(c.returncode, 0)
            self.assertIn('unsupported requested capability', c.stderr)
            self.assertFalse(dest.exists())
            d = subprocess.run(CLI + [
                'convert', 'moirai-chat', str(source), GOAL,
                'owlpack', str(base / 'text-only'), '--allow-loss', 'source-model'
            ], capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(d.stdout)['status'], 'staged_verified_offline')

    def test_unknown_adapters_or_requirements_fail_closed(self):
        for args in (('invalid', 'owlpack', 'offline-text'),
                     ('owlpack', 'invalid', 'offline-text'),
                     ('owlpack', 'owlpack', 'future-resume')):
            with self.subTest(args=args), self.assertRaises(ValueError):
                require_capability(*args)


if __name__ == '__main__':
    unittest.main()
