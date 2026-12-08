"""One-shot Claude -> OWL -> Codex *file* pipeline; synthetic QA only."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.test_native_export import (
    PINNED_AVAILABLE, TEST_BINARY, create_handoff as create_source_handoff)
from tests.test_claude_visible_projection import (
    messages_for_route, native_fixture, write_records)
from workledger.assets import unpack_bundle
from workledger.claude_codex_handoff import (
    create_handoff, verify_handoff)
from workledger.portable import canonical, digest

ENABLED = os.environ.get('OWL_TEST_CLAUDE_CODEX_PIPELINE') == '1'
READY = ENABLED and PINNED_AVAILABLE and shutil.which('bwrap')


class ClaudeCodexHandoffTests(unittest.TestCase):
    def test_explicit_all_three_approvals_required_before_source_read(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            output=root/'not-created'
            for flags in [
                {},
                {'acknowledge_loss': True},
                {'acknowledge_loss':True,'acknowledge_plaintext':True},
                {'acknowledge_loss':True,'acknowledge_tool_loss':True},
                {'acknowledge_plaintext':True,'acknowledge_tool_loss':True},
            ]:
                with self.subTest(flags=flags):
                    with self.assertRaisesRegex(ValueError,'require --acknowledge-loss'):
                        create_handoff(root/'DOES-NOT-EXIST',root/'NO-ROUTE','goal',
                                       '/invalid/moirai',output,**flags)
                    self.assertFalse(output.exists())

    @unittest.skipUnless(READY,'opt-in pinned Moirai and bubblewrap required')
    def test_one_command_realistic_native_handoff_and_integrity(self):
        with tempfile.TemporaryDirectory(prefix='owl-claude-codex-test-') as d:
            root=Path(d)
            route=create_source_handoff(root)
            goal=unpack_bundle(route/'context.owlpack')[0]['goal']
            original=messages_for_route(route)
            source=write_records(root/'source-claude.jsonl',native_fixture(original))
            target=root/'published'
            completed=create_handoff(
                source,route,goal,TEST_BINARY,target,model='gpt-5',
                acknowledge_loss=True,acknowledge_plaintext=True,
                acknowledge_tool_loss=True)
            self.assertEqual(completed['status'],'verified_offline_handoff')
            self.assertEqual(completed['source_visible_messages'],4)
            self.assertEqual(completed['source_tool_records_not_transferred'],1)
            self.assertEqual(completed['codex_native_messages'],5)
            self.assertFalse(completed['codex_runtime_resumed'])
            verified=verify_handoff(target)
            self.assertEqual(verified,completed)
            self.assertEqual(target.stat().st_mode & 0o077,0)
            self.assertTrue(all(p.stat().st_mode & 0o077 == 0
                                for p in (target/'claude-visible').iterdir()))
            self.assertEqual((target/'claude-visible'/'source.original.jsonl').read_bytes(),
                             source.read_bytes())
            receipt=json.loads((target/'handoff-receipt.json').read_text())
            self.assertFalse(receipt['real_model_inference_performed'])
            self.assertFalse(receipt['tool_executions_replayed'])
            self.assertFalse(receipt['codex_runtime_resumed'])
            self.assertFalse(receipt['sender_cryptographically_authenticated'])
            self.assertTrue(receipt['raw_native_source_stored_unencrypted'])
            self.assertEqual(receipt['original_route_prefix_verified'],3)
            self.assertEqual(receipt['codex_candidate_events_verified'],5)
            with self.assertRaises(FileExistsError):
                create_handoff(source,route,goal,TEST_BINARY,target,
                               acknowledge_loss=True,acknowledge_plaintext=True,
                               acknowledge_tool_loss=True)

            # A re-sealed raw candidate must still match its independently
            # verified source native file, event builder and receipt.
            candidate=target/'codex-candidate'
            candidate_file=candidate/'candidate-session.jsonl'
            candidate_file.write_bytes(candidate_file.read_bytes()+b'\n')
            marker=candidate/'READY.json'
            ready=json.loads(marker.read_text())
            ready['files']['candidate-session.jsonl']=digest(candidate_file.read_bytes())
            marker.write_bytes(canonical(ready))
            with self.assertRaises(ValueError):
                verify_handoff(target)

    @unittest.skipUnless(READY,'opt-in pinned Moirai and bubblewrap required')
    def test_prepublication_failure_does_not_publish_partial_directory(self):
        with tempfile.TemporaryDirectory(prefix='owl-claude-codex-fail-') as d:
            root=Path(d);route=create_source_handoff(root)
            goal=unpack_bundle(route/'context.owlpack')[0]['goal']
            source=write_records(root/'native.jsonl',
                                 native_fixture(messages_for_route(route)))
            out=root/'must-not-publish'
            with patch('workledger.claude_codex_handoff.stage_candidate',
                       side_effect=RuntimeError('simulated downstream error')):
                with self.assertRaisesRegex(RuntimeError,'simulated downstream'):
                    create_handoff(source,route,goal,TEST_BINARY,out,
                                   acknowledge_loss=True,acknowledge_plaintext=True,
                                   acknowledge_tool_loss=True)
            self.assertFalse(out.exists())
            self.assertFalse(any(p.name.startswith('.owl-claude-codex-')
                                 for p in root.iterdir()))

    @unittest.skipUnless(READY,'opt-in pinned Moirai and bubblewrap required')
    def test_installed_cli_calls_with_explicit_consent(self):
        with tempfile.TemporaryDirectory(prefix='owl-claude-codex-cli-') as d:
            root=Path(d);route=create_source_handoff(root)
            goal=unpack_bundle(route/'context.owlpack')[0]['goal']
            source=write_records(root/'native.jsonl',
                                 native_fixture(messages_for_route(route)))
            out=root/'cli-package'
            cli=[sys.executable,'-m','workledger.route_cli']
            cmd=cli+['prepare-claude-to-codex',str(source),str(route),goal,
                     str(out),'--moirai-binary',str(TEST_BINARY),
                     '--acknowledge-loss','--acknowledge-plaintext',
                     '--acknowledge-tool-loss']
            proc=subprocess.run(cmd,check=True,capture_output=True,text=True,
                                timeout=60)
            self.assertFalse(json.loads(proc.stdout)['codex_runtime_resumed'])
            checked=subprocess.run(cli+['verify-claude-to-codex',str(out)],
                                   check=True,capture_output=True,text=True,
                                   timeout=60)
            self.assertEqual(json.loads(checked.stdout)['codex_native_messages'],5)


if __name__=='__main__':
    unittest.main()
