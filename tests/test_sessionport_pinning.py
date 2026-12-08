"""Synthetic negative tests for pinned SessionPort modules and import ordering.

Only tests the already-pinned SessionPort 0.3.2 package when explicitly
provided. A forged file contains a benign marker write that MUST NOT execute.
Never loads real user sessions, credentials, or agent stores.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[1]
SANDBOX = Path('/opt/owl-isolated/staging/native-bridge-sandbox')
PACKAGE = os.environ.get('OWL_TEST_SESSIONPORT_PACKAGE', '')
READY = bool(PACKAGE and Path(PACKAGE).is_dir() and SANDBOX.is_dir()
             and shutil.which('node'))


@unittest.skipUnless(READY, 'requires explicit pinned SessionPort test package')
class SessionPortPinningTests(unittest.TestCase):
    def _fixture(self, root, typ):
        original = Path(PACKAGE)
        copied = root / 'package'
        shutil.copytree(original, copied)
        chat = root / 'synthetic-chat.json'
        chat.write_text(json.dumps({'model': 'fixture-model', 'messages': [
            {'role': 'user', 'content': 'SYNTHETIC_OWL_PIN_TEST'},
            {'role': 'assistant', 'content': 'synthetic answer'},
        ]}))
        probe = REPO / 'qa/native_reuse' / (
            'claude_sessionport_probe.mjs'
            if typ == 'claude' else 'sessionport_codex.mjs')
        target = root / ('out-' + typ)
        return copied, chat, probe, target

    def test_both_native_probes_refuse_mutated_executable_without_import(self):
        for typ in ('claude', 'codex'):
            with self.subTest(typ=typ), tempfile.TemporaryDirectory(
                    prefix='owl-pin-security-', dir=SANDBOX) as dirname:
                root = Path(dirname)
                copied, chat, probe, target = self._fixture(root, typ)
                marker = root / 'UNTRUSTED_JS_EXECUTED.txt'
                javascript = copied / 'dist' / 'importers' / (typ + '.js')
                assert javascript.is_file()
                with javascript.open('a') as stream:
                    stream.write(
                        "\nimport {writeFileSync as forgedWrite} from 'node:fs';\n"
                        "forgedWrite(" + json.dumps(str(marker)) + ", 'BAD');\n"
                    )
                completed = subprocess.run(
                    ['node', str(probe), str(copied), str(chat), str(target)],
                    capture_output=True, text=True, timeout=12)
                self.assertNotEqual(completed.returncode, 0)
                self.assertIn('file digest mismatch', completed.stderr)
                self.assertFalse(marker.exists())
                self.assertFalse(target.exists())

    def test_version_string_does_not_make_untrusted_package_safe(self):
        with tempfile.TemporaryDirectory(
                prefix='owl-pin-version-', dir=SANDBOX) as dirname:
            root = Path(dirname)
            copied, chat, probe, target = self._fixture(root, 'claude')
            metadata = copied / 'package.json'
            value = json.loads(metadata.read_text())
            self.assertEqual((value['name'], value['version']), ('sessionport', '0.3.2'))
            value['description'] = 'tampered but original name and version'
            metadata.write_text(json.dumps(value))
            completed = subprocess.run(
                ['node', str(probe), str(copied), str(chat), str(target)],
                capture_output=True, text=True, timeout=12)
            self.assertNotEqual(completed.returncode, 0)
            self.assertIn('file digest mismatch: package.json', completed.stderr)
            self.assertFalse(target.exists())

    def test_complete_pinned_package_still_works_for_claude_synthetic(self):
        with tempfile.TemporaryDirectory(
                prefix='owl-pin-valid-', dir=SANDBOX) as dirname:
            root = Path(dirname)
            copied, chat, probe, target = self._fixture(root, 'claude')
            completed = subprocess.run(
                ['node', str(probe), str(copied), str(chat), str(target)],
                capture_output=True, text=True, timeout=15, check=True)
            result = json.loads(completed.stdout)
            self.assertEqual(result['status'], 'third_party_claude_file_roundtrip_verified')
            self.assertEqual(result['source_messages'], 2)
            self.assertEqual(result['recovered_messages'], 2)
            self.assertFalse(result['official_claude_runtime_acceptance'])
            self.assertFalse(result['native_agent_invoked'])


if __name__ == '__main__':
    unittest.main()
