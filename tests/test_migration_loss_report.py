"""User-visible omissions are metadata-only, bounded and kept private."""
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workledger.auto_cli import scan_project, MAX_EXCLUSION_EXAMPLES
from workledger.library_migration import inventory
from workledger.quickstart import run_unified_migration


class MigrationLossReportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='owl-loss-report-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.library = self.root/'projects'; self.library.mkdir()
        self.project = self.library/'Example'; self.project.mkdir()
        (self.project/'README.md').write_text('# Local example\n')
        (self.project/'reference.pdf').write_bytes(b'EXCLUDED CONTENT MUST NEVER BE READ')
        (self.project/'.env').write_text('DO_NOT_READ_PRIVATE_VALUE=fixture-only')
        hidden = self.project/'public/.github'; hidden.mkdir(parents=True)
        (hidden/'ci.yml').write_text('never copied')

    def test_explanations_do_not_read_exclusions_or_change_the_export_selection(self):
        before = scan_project(self.project)
        examples = []
        with patch.object(Path, 'read_bytes', side_effect=AssertionError('no contents')), \
                patch.object(Path, 'read_text', side_effect=AssertionError('no contents')):
            after = scan_project(self.project, exclusion_examples=examples)
        self.assertEqual(before, after)
        self.assertIn({'path':'reference.pdf','kind':'unsupported or private entry'}, examples)
        self.assertIn({'path':'public/.github/','kind':'ignored folder'}, examples)
        self.assertNotIn('.env', str(examples))
        self.assertTrue(any(item['path'] is None for item in examples))

    def test_example_limit_does_not_truncate_exclusion_counts(self):
        for n in range(35): (self.project/f'file-{n:02}.pdf').touch()
        details = inventory(self.library, explain_exclusions=True)['projects'][0]
        self.assertEqual(len(details['exclusion_examples']),MAX_EXCLUSION_EXAMPLES)
        self.assertGreater(sum(details['excluded'].values()),len(details['exclusion_examples']))
        self.assertNotIn('exclusion_examples',inventory(self.library)['projects'][0])

    def test_sensitive_hidden_prefix_and_control_characters_are_not_printable_samples(self):
        (self.project/'public/.github-private').mkdir()
        (self.project/'bad\x1bname.pdf').touch()
        examples=[]; scan_project(self.project,exclusion_examples=examples)
        self.assertNotIn('.github-private',str(examples))
        self.assertNotIn('\x1b',str(examples))

    def migrate(self, out, *, confirmation='YES', continue_after=False):
        answers=iter(['',str(self.library),'2',confirmation])
        def read(prompt):
            if 'Transfer ALL' in prompt:
                self.assertIn('reference.pdf',out.getvalue())
                self.assertIn('What will not transfer',out.getvalue())
            return next(answers)
        return run_unified_migration(read,lambda prompt:'private fixture passphrase 2026',
                                     out,base=self.root/'config',continue_after=continue_after)

    def test_verified_flow_has_private_persistent_report_without_secret_or_chat_text(self):
        out=io.StringIO();result=self.migrate(out)
        report=Path(result['report']); text=report.read_text()
        self.assertEqual(report.stat().st_mode & 0o777,0o600)
        self.assertIn('Integrity verified for 1 recipient context.',text)
        self.assertIn('reference.pdf',text);self.assertIn('public/.github/',text)
        self.assertIn('excluded folder counts once',text)
        self.assertIn('does not verify completion of your task',text)
        self.assertNotIn('DO_NOT_READ_PRIVATE_VALUE',text)
        self.assertNotIn('private fixture passphrase',text)
        self.assertNotIn('EXCLUDED CONTENT',text)
        self.assertIn('Migration and loss report: '+str(report),out.getvalue())
        recipient=report.parent/'projects/recipients/Example/codex/project'
        self.assertFalse((recipient/'MIGRATION_REPORT.txt').exists())
        self.assertTrue((self.project/'reference.pdf').exists())

    def test_decline_has_no_output_or_password_prompt(self):
        answers=iter(['',str(self.library),'2','no'])
        with patch('workledger.quickstart._password') as password:
            with self.assertRaisesRegex(ValueError,'no explicit confirmation'):
                run_unified_migration(lambda prompt:next(answers),out=io.StringIO(),
                                       base=self.root/'config')
            password.assert_not_called()
        self.assertFalse((self.root/'config/transfers').exists())

    def test_report_failure_retains_verified_transfer_and_never_starts_a_model(self):
        out=io.StringIO()
        with patch('workledger.quickstart._write_migration_report',side_effect=OSError), \
                patch('workledger.quickstart.continue_migrated') as model:
            with self.assertRaisesRegex(ValueError,'Transfer verified and retained'):
                self.migrate(out,continue_after=True)
            model.assert_not_called()
        roots=list((self.root/'config/transfers').glob('run-*'))
        self.assertEqual(len(roots),1)
        self.assertTrue((roots[0]/'projects/READY.json').is_file())

    def test_prepared_task_path_is_saved_even_when_native_setup_is_missing(self):
        answers=iter(['',str(self.library),'2','YES','Continue the unfinished task','YES','no'])
        out=io.StringIO()
        with patch('workledger.native_continuation.run',return_value={
                'status':'NATIVE_CLI_MISSING','target':'codex','provider_call_attempted':False}):
            result=run_unified_migration(lambda prompt:next(answers),
                                        lambda prompt:'private fixture passphrase 2026',out,
                                        base=self.root/'config',continue_after=True)
        root=Path(result['destination']);report=Path(result['report']).read_text()
        self.assertIn('Task workspace (agent edits appear here): '+str(root/'continuation/run/workspace'),report)
        self.assertIn('not in these reference copies',report)
        self.assertIn('7. Run prepared task',out.getvalue())

    def test_report_append_refuses_a_link_without_changing_its_target(self):
        from workledger.quickstart import _record_task_workspace
        target=self.root/'untouched.txt';target.write_text('unchanged')
        link=self.root/'report.txt';link.symlink_to(target)
        with self.assertRaises(OSError):_record_task_workspace(link,self.root/'workspace')
        self.assertEqual(target.read_text(),'unchanged')


if __name__ == '__main__':
    unittest.main()
