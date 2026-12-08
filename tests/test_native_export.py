"""Test-only pinned Moirai native file exports; never launch native agents."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.test_router import GOAL, fixtures
from workledger.native_export import (
    PINNED_MOIRAI_SHA256, export_native, verify_native)
from workledger.router import route
from workledger.portable import digest, canonical

CLI = [sys.executable, '-m', 'workledger.route_cli']
TEST_BINARY = os.environ.get('OWL_TEST_MOIRAI_BIN', '')
PINNED_AVAILABLE = bool(
    TEST_BINARY and Path(TEST_BINARY).is_file()
    and digest(Path(TEST_BINARY).read_bytes()) == PINNED_MOIRAI_SHA256
    and shutil.which('bwrap')
)


def create_handoff(base, *, include_goal=True):
    source = fixtures(base)['owlpack']
    output = base / ('verified-route' if include_goal else 'missing-goal-route')
    route('owlpack', source, GOAL, 'moirai-chat', output,
          model='synthetic-model', include_goal=include_goal,
          allow_loss=[] if include_goal else ['target-goal'])
    return output


class NativeExportTests(unittest.TestCase):
    def test_explicit_format_and_pinned_binary_required(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            existing = create_handoff(root)
            invalid = root / 'invalid-binary'
            invalid.write_bytes(b'unsigned-no-execution')
            invalid.chmod(0o700)
            with self.assertRaisesRegex(ValueError, 'SHA256 mismatch'):
                export_native(existing, 'codex', invalid, root / 'refused')
            self.assertFalse((root / 'refused').exists())
            with self.assertRaisesRegex(ValueError, 'unsupported experimental native format'):
                export_native(existing, 'unknown', invalid, root / 'unknown')
            self.assertFalse((root / 'unknown').exists())
            with self.assertRaises(ValueError):
                export_native(existing, 'codex', root / 'missing-bin', root / 'missing')
            self.assertFalse((root / 'missing').exists())

    def test_uninjected_goal_refused_without_publishing(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            route_dir = create_handoff(root, include_goal=False)
            with self.assertRaisesRegex(ValueError, 'continuation goal'):
                export_native(route_dir, 'codex', root / 'nonexistent',
                              root / 'not-created')
            self.assertFalse((root / 'not-created').exists())

    @unittest.skipUnless(PINNED_AVAILABLE, 'pinned binary + bubblewrap test gate unavailable')
    def test_real_pinned_conversion_for_both_native_file_formats(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            route_dir = create_handoff(root)
            for fmt in ('codex', 'claude-code'):
                with self.subTest(fmt=fmt):
                    target = root / (fmt + '-file')
                    result = export_native(route_dir, fmt, TEST_BINARY, target)
                    self.assertEqual(result['status'], 'native_file_staged_verified')
                    self.assertEqual(result['messages'], 3)
                    self.assertFalse(result['native_runtime_resumed'])
                    checked = verify_native(target)
                    self.assertEqual(checked['status'], 'verified')
                    self.assertEqual(checked['messages'], 3)
                    loss = json.loads((target/'native-report.json').read_text())
                    self.assertFalse(loss['target_native_store_modified'])
                    self.assertFalse(loss['official_native_runtime_acceptance_verified'])
                    self.assertFalse(loss['model_inference_performed'])
                    self.assertFalse(loss['tool_calls_replayed'])
                    self.assertEqual(loss['engine_sha256'], PINNED_MOIRAI_SHA256)
                    self.assertEqual((target/'source.owlroute').stat().st_mode & 0o077, 0)
                    for file in target.iterdir():
                        self.assertEqual(file.stat().st_mode & 0o077, 0)
                    self.assertEqual(target.stat().st_mode & 0o077, 0)
                    with self.assertRaises(FileExistsError):
                        export_native(route_dir, fmt, TEST_BINARY, target)

    @unittest.skipUnless(PINNED_AVAILABLE, 'pinned binary + bubblewrap test gate unavailable')
    def test_native_export_uses_one_verified_route_snapshot_during_race(self):
        from workledger import native_export
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            route_dir = create_handoff(root)
            original_execute = native_export._execute_moirai
            triggered = []

            def mutate_live_route(binary, input_file, fmt, output, home):
                # This runs after the archive snapshot was captured. The
                # mutable source must NOT influence converter input, goal,
                # native JSONL or the bundled original source evidence.
                triggered.append(True)
                (route_dir / 'target.json').write_text(
                    '{"model":"changed","messages":[{"role":"user","content":"RACE"}]}')
                self.assertFalse((input_file.parent / 'source.owlroute').exists())
                self.assertFalse((input_file.parent / 'context.owlpack').exists())
                return original_execute(binary, input_file, fmt, output, home)

            with patch('workledger.native_export._execute_moirai',
                       side_effect=mutate_live_route):
                output_dir = root / 'race-safe-native'
                result = export_native(route_dir, 'codex', TEST_BINARY, output_dir)
            self.assertTrue(triggered)
            self.assertEqual(result['messages'], 3)
            self.assertEqual(verify_native(output_dir)['messages'], 3)
            self.assertNotIn(b'RACE', (output_dir / 'native-session.jsonl').read_bytes())

    @unittest.skipUnless(PINNED_AVAILABLE, 'pinned binary + bubblewrap test gate unavailable')
    def test_native_export_executes_checked_binary_bytes_not_mutated_path(self):
        from workledger import native_export
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            route_dir = create_handoff(root)
            replaceable = root / 'replaceable-moirai'
            shutil.copy2(TEST_BINARY, replaceable)
            replaceable.chmod(0o700)
            original_check = native_export._pinned_binary
            calls = []

            def swap_after_digest(path):
                checked_bytes = original_check(path)
                self.assertEqual(digest(checked_bytes), PINNED_MOIRAI_SHA256)
                # A replacement on the caller path must not become the
                # code that bubblewrap executes after the check.
                replaceable.write_bytes(b'UNPINNED_REPLACEMENT_DO_NOT_EXECUTE')
                replaceable.chmod(0o700)
                calls.append(True)
                return checked_bytes

            with patch('workledger.native_export._pinned_binary',
                       side_effect=swap_after_digest):
                output_dir = root / 'checked-bytes-native'
                export_native(route_dir, 'claude-code', replaceable, output_dir)
            self.assertTrue(calls)
            self.assertEqual(verify_native(output_dir)['messages'], 3)
            self.assertEqual((output_dir / 'native-report.json').is_file(), True)

    @unittest.skipUnless(PINNED_AVAILABLE, 'pinned binary + bubblewrap test gate unavailable')
    def test_reject_tampered_native_files_even_when_ready_digest_resealed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            route_dir = create_handoff(root)
            target = root/'codex-file'
            export_native(route_dir, 'codex', TEST_BINARY, target)
            self.assertEqual(verify_native(target)['status'], 'verified')
            native = target/'native-session.jsonl'
            original = native.read_text()
            native.write_text(original.replace(
                'SYNTHETIC_PRIVATE_NONLIVE_CONTEXT', 'SYNTHETIC_TAMPERED'))
            # Also re-seal the easy SHA256 checksum to prove independent
            # OWL source re-import detects a false positive.
            report_file = target/'native-report.json'
            report = json.loads(report_file.read_text())
            report['native_file_sha256'] = digest(native.read_bytes())
            report_file.write_bytes(canonical(report))
            ready_file = target/'READY.json'
            ready = json.loads(ready_file.read_text())
            ready['files']['native-session.jsonl'] = digest(native.read_bytes())
            ready['files']['native-report.json'] = digest(report_file.read_bytes())
            ready_file.write_bytes(canonical(ready))
            with self.assertRaisesRegex(ValueError, 'independent OWL reimport differs'):
                verify_native(target)

    @unittest.skipUnless(PINNED_AVAILABLE, 'pinned binary + bubblewrap test gate unavailable')
    def test_installed_cli_exports_and_verifies_native_file(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            route_dir = create_handoff(root)
            target = root/'native-target'
            start = subprocess.run(CLI + [
                'export-native', str(route_dir), 'claude-code', str(target),
                '--moirai-binary', TEST_BINARY],
                check=True, text=True, capture_output=True)
            self.assertEqual(json.loads(start.stdout)['messages'], 3)
            validated = subprocess.run(
                CLI + ['verify-native', str(target)],
                check=True, text=True, capture_output=True)
            self.assertEqual(json.loads(validated.stdout)['status'], 'verified')


if __name__ == '__main__':
    unittest.main()
