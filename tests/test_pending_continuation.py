"""Recover verified preparation after setup without repeating transfer or consent."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workledger.native_continuation import inspect_pending, prepare
from workledger.public_cli import main
from workledger.unified_transfer import export_transfer


class PendingContinuationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='owl-pending-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        project = self.root / 'source'; project.mkdir()
        (project / 'tickets.py').write_text('def ticket(n): return n\n')
        self.bundle = self.root / 'private folder'; self.bundle.mkdir()
        self.archive = self.bundle / 'source.owltransfer'
        self.destination = self.bundle / 'run'
        with patch('workledger.native_session_auto._stores', return_value={
                'codex': self.root / 'empty-codex', 'claude': self.root / 'empty-claude'}):
            export_transfer(project, self.archive, 'Continue', acknowledge_private_history=True)
        prepare(self.archive, 'claude', self.destination, 'Continue', acknowledge_private_history=True)

    def test_inspection_resolves_both_parent_and_prepared_folder_without_calls(self):
        for path in (self.bundle, self.destination):
            with patch('workledger.native_continuation._run_native') as model:
                output=io.StringIO()
                with contextlib.redirect_stdout(output):
                    self.assertEqual(main(['continue','pending',str(path)]),0)
                model.assert_not_called()
            result=json.loads(output.getvalue())
            self.assertEqual(result['status'],'VERIFIED_PENDING_CONTINUATION')
            self.assertEqual(result['destination'],str(self.destination))
            self.assertEqual(result['source_archive'],str(self.archive))
            self.assertFalse(result['model_called'])
        self.assertFalse((self.destination/'evidence').exists())
        self.destination.rename(self.bundle/'continuation')
        self.assertEqual(inspect_pending(self.bundle)['destination'],str(self.bundle/'continuation'))

    def test_recovery_refuses_attempted_tampered_and_symlinked_preparations(self):
        evidence=self.destination/'evidence';evidence.mkdir()
        with self.assertRaisesRegex(FileExistsError,'already attempted'):
            inspect_pending(self.bundle)
        evidence.rmdir()
        (self.destination/'verified-import/project/tickets.py').write_text('tampered')
        with self.assertRaises(ValueError):
            inspect_pending(self.destination)
        link=self.root/'linked';link.symlink_to(self.bundle,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'symlink'):
            inspect_pending(link)

    def test_migration_layout_and_intermediate_symlink(self):
        migration=self.root/'migration';migration.mkdir()
        (migration/'continuation').symlink_to(self.bundle,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'symlink'):
            inspect_pending(migration)
        (migration/'continuation').unlink()
        self.bundle.rename(migration/'continuation')
        info=inspect_pending(migration)
        self.assertEqual(info['destination'],str(migration/'continuation/run'))

    def test_ambiguous_preparations_require_exact_folder(self):
        prepare(self.archive,'codex',self.bundle/'continuation','Other task',acknowledge_private_history=True)
        with self.assertRaisesRegex(ValueError,'Multiple preparations'):
            inspect_pending(self.bundle)
        self.assertEqual(inspect_pending(self.destination)['target'],'claude')

    def test_public_cli_requires_fresh_approval_and_propagates_setup_failure(self):
        for flags,expected in [([],0),(['--approve-workspace-write'],2),
                               (['--create-file','new.py'],2),(['--approve-model-call'],2)]:
            with patch('workledger.native_continuation.run',return_value={
                    'status':'NEEDS_NATIVE_CLI_LOGIN','target':'claude','model_calls':0}) as run, \
                 contextlib.redirect_stdout(io.StringIO()),contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(['continue','pending',str(self.bundle),*flags]),expected)
            self.assertEqual(run.called,flags==['--approve-model-call'])

    def test_wizard_decline_is_read_only_and_writes_are_reapproved(self):
        from workledger.quickstart import pending_prompt
        for consent in (False,True):
            replies=iter([str(self.bundle),'YES' if consent else 'no', 'YES','YES'])
            with patch('workledger.native_continuation.run',return_value={
                    'status':'NEEDS_NATIVE_CLI_LOGIN','target':'claude','model_calls':0}) as run:
                output=io.StringIO()
                pending_prompt(lambda _:next(replies),output)
            self.assertEqual(run.called,consent)
            if consent:
                self.assertTrue(run.call_args.kwargs['approve_workspace_write'])
                self.assertIn('claude auth login',output.getvalue())
                self.assertIn('7. Run prepared task',output.getvalue())
            self.assertFalse((self.destination/'evidence').exists())

    def test_external_archive_gets_usable_quoted_run_guidance(self):
        import shlex
        from workledger.quickstart import continue_prompt
        output=io.StringIO();destination=self.root/"new run's folder"
        replies=iter([str(self.archive),'2','Continue','YES','YES','no'])
        with patch('workledger.quickstart._output_parent',return_value=destination), \
             patch('workledger.native_continuation.run',return_value={
                 'status':'NEEDS_NATIVE_CLI_LOGIN','target':'claude','model_calls':0}):
            continue_prompt(lambda _:next(replies),output)
        line=next(line for line in output.getvalue().splitlines() if 'fresh approval:' in line)
        self.assertEqual(shlex.split(line.split('fresh approval: ',1)[1]),
            ['owl','continue','run',str(self.archive),'--destination',str(destination),'--approve-model-call'])
        self.assertNotIn('Private evidence:',output.getvalue())
        self.assertNotIn('7. Run prepared task',output.getvalue())
