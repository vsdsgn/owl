"""Synthetic redacted provider evidence -> immutable multi-provider handoff."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tests.test_openrouter_shape_recovery import MARKER, SECRET, write
from workledger.openrouter_shape_recovery import (
    accept_evidence, verify_accepted_evidence,
)

CLI = [sys.executable, '-m', 'workledger.openrouter_shape_recovery_cli']


class EvidenceAcceptanceTests(unittest.TestCase):
    def test_acceptance_recovers_verified_text_and_four_inert_handoffs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            result = accept_evidence(write(root), root / 'result')
            self.assertEqual(result['status'], 'hash_verified_fixed_synthetic_marker')
            self.assertTrue(result['reasoning_details_present_unpreserved'])
            self.assertFalse(result['source_response_authenticated'])
            checked = verify_accepted_evidence(root / 'result')
            self.assertEqual(checked['status'], 'verified')
            self.assertEqual(checked['message_count'], 3)
            self.assertEqual(set(checked['providers']),
                             {'openai', 'openrouter', 'anthropic', 'gemini'})
            self.assertEqual(checked['provider_calls_attempted'], 0)
            for file in (root / 'result').rglob('*'):
                self.assertEqual(file.stat().st_mode & 0o077, 0)
            for item in (root / 'result' / 'requests').glob('*.json'):
                body = json.loads(item.read_text())
                self.assertFalse(body['network_permitted'])
                self.assertFalse(body['tool_replay_permitted'])
                self.assertIn(MARKER, json.dumps(body))
                self.assertNotIn(SECRET, json.dumps(body))
            for file in ('acceptance.json', 'READY.json'):
                self.assertNotIn(SECRET, (root / 'result' / file).read_text())

    def test_changed_provider_request_and_extra_file_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            accept_evidence(write(root), root / 'result')
            provider = root / 'result' / 'requests' / 'gemini.json'
            source = provider.read_bytes()
            provider.write_bytes(source + b' ')
            with self.assertRaisesRegex(ValueError, 'does not match archive'):
                verify_accepted_evidence(root / 'result')
            provider.write_bytes(source)
            extra = root / 'result' / 'unexpected.json'
            extra.write_text('{}')
            with self.assertRaisesRegex(ValueError, 'unexpected acceptance'):
                verify_accepted_evidence(root / 'result')

    def test_tampered_source_and_raw_archives_are_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            accept_evidence(write(root), root / 'result')
            attempt = root / 'result' / 'source' / 'attempt.json'
            content = attempt.read_text()
            attempt.write_text(content + ' ')
            with self.assertRaisesRegex(ValueError, 'source checksum mismatch'):
                verify_accepted_evidence(root / 'result')
            attempt.write_text(content)
            archive = root / 'result' / 'recovered' / 'context.owlpack'
            original = archive.read_bytes()
            archive.write_bytes(original + b'corruption')
            with self.assertRaises(ValueError):
                verify_accepted_evidence(root / 'result')

    def test_symlinks_and_reused_destinations_never_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = write(root)
            result = root / 'result'
            accept_evidence(source, result)
            with self.assertRaises(FileExistsError):
                accept_evidence(source, result)
            link = root / 'link'
            link.symlink_to(result)
            with self.assertRaisesRegex(ValueError, 'invalid acceptance'):
                verify_accepted_evidence(link)
            original = result / 'requests' / 'openai.json'
            saved = root / 'saved.json'
            original.rename(saved)
            original.symlink_to(saved)
            with self.assertRaisesRegex(ValueError, 'unsafe symlink'):
                verify_accepted_evidence(result)

    def test_bad_source_fails_closed_without_publishing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = write(root)
            shape = source / 'provider-shape.json'
            record = json.loads(shape.read_text())
            record['assistant_text_sha256'] = '0'*64
            shape.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, 'expected synthetic marker'):
                accept_evidence(source, root / 'result')
            self.assertFalse((root / 'result').exists())
            self.assertFalse(list(root.glob('.owl-real-evidence-*')))

    def test_cli_end_to_end_does_not_log_synthetic_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = write(root)
            accepted = subprocess.run(CLI + [
                'accept-evidence', str(source), str(root / 'result')],
                capture_output=True, text=True)
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            verified = subprocess.run(CLI + [
                'verify-acceptance', str(root / 'result')],
                capture_output=True, text=True)
            self.assertEqual(verified.returncode, 0, verified.stderr)
            self.assertEqual(json.loads(verified.stdout)['message_count'], 3)
            for proc in (accepted, verified):
                self.assertNotIn(MARKER, proc.stdout + proc.stderr)
                self.assertNotIn(SECRET, proc.stdout + proc.stderr)
                self.assertFalse(json.loads(proc.stdout)['network_permitted'])


if __name__ == '__main__':
    unittest.main()
