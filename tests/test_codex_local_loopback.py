"""Official Codex 0.153.0 real turn with OFFLINE locally scripted Responses API.

Opt-in and isolated. This tests the genuine Codex app-server and transport,
not model reasoning or real provider availability.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest
import tempfile

from interop.codex_local_loopback_e2e import run, ROOT, PINNED_BINARY, REPLY, PROMPT
from interop.independent_consumer import consume
from workledger.assets import unpack_bundle
from workledger.native_export import PINNED_MOIRAI_SHA256
from workledger.portable import digest


def ready():
    if os.environ.get('OWL_TEST_CODEX_LOOPBACK') != '1':
        return False
    binary = Path(PINNED_BINARY)
    return (ROOT.is_dir() and shutil.which('bwrap') and
            binary.is_file() and digest(binary.read_bytes()) == PINNED_MOIRAI_SHA256)


@unittest.skipUnless(ready(), 'explicit Codex offline loopback opt-in + pinned Moirai required')
class CodexLocalLoopbackTests(unittest.TestCase):
    def test_actual_native_turn_and_returned_owl_artifact(self):
        with tempfile.TemporaryDirectory(prefix='owl-codex-test-output-', dir=ROOT) as td:
            output = Path(td)/'new-output'
            status = run(output)
            self.assertEqual(status['status'], 'offline_codex_mock_continuation_pass')
            self.assertTrue(status['synthetic_local_model_only'])
            self.assertEqual(status['external_model_calls'], 0)
            receipt = json.loads((output/'receipt.json').read_text())
            self.assertEqual(receipt['original_messages'], 3)
            self.assertEqual(receipt['returned_messages'], 5)
            self.assertEqual(receipt['new_messages'], 2)
            self.assertTrue(receipt['new_assistant_answer_seen_in_official_codex'])
            self.assertTrue(receipt['all_original_messages_preserved'])
            self.assertTrue(receipt['network_namespace_isolated'])
            self.assertFalse(receipt['real_provider_inference_performed'])
            self.assertFalse(receipt['automatic_tool_replay'])
            self.assertEqual(receipt['real_provider_cost_usd'], 0)
            envelope, assets, _ = unpack_bundle(output/'returned.owlpack')
            self.assertEqual(envelope['goal'], 'Continue synthetic OWL work')
            self.assertEqual(len(envelope['messages']), 5)
            self.assertEqual(envelope['messages'][3], {'role':'user','content':PROMPT})
            self.assertEqual(envelope['messages'][4], {'role':'assistant','content':REPLY})
            self.assertEqual(envelope['messages'][0]['content'],
                             'SYNTHETIC_PRIVATE_NONLIVE_CONTEXT')
            self.assertFalse(assets)
            independently = consume(output/'returned.owlpack')
            self.assertEqual(independently['envelope'], envelope)
            self.assertEqual(receipt['owl_archive_sha256'],
                             digest((output/'returned.owlpack').read_bytes()))
            self.assertEqual(output.stat().st_mode & 0o077, 0)
            self.assertTrue(all(p.stat().st_mode & 0o077 == 0
                                for p in output.iterdir()))
            with self.assertRaises(FileExistsError):
                run(output)


if __name__ == '__main__':
    unittest.main()
