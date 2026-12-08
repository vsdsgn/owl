"""Managed task selection verifies integrity without models, keys or mutations."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workledger.native_continuation import prepare
from workledger.public_cli import main
from workledger.quickstart import pending_prompt, wizard
from workledger.unified_transfer import export_transfer


class SavedTaskCatalogTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='owl-saved-catalog-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.config = self.root/'config'
        home = self.root/'home'; home.mkdir()
        env = patch.dict(os.environ, {'HOME':str(home), 'OWL_CONFIG_HOME':str(self.config)}, clear=True)
        env.start(); self.addCleanup(env.stop)
        project = self.root/'source'; project.mkdir()
        (project/'README.md').write_text('# Unchanged source')
        self.archive = self.root/'source.owltransfer'
        with patch('workledger.native_session_auto._stores', return_value={
                'codex':self.root/'missing-codex', 'claude':self.root/'missing-claude'}):
            export_transfer(project, self.archive, 'PRIVATE_SOURCE_GOAL', acknowledge_private_history=True)

    def task(self, identity='a'*12, target='gemini', kind='migration'):
        root = self.config/'transfers'/('run-'+identity)
        root.mkdir(parents=True)
        if kind == 'migration':
            archive = root/'continuation/source.owltransfer'
            destination = root/'continuation/run'
        else:
            archive = root/'source.owltransfer'
            destination = root/('continuation' if kind == 'recovery' else 'run')
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_bytes(self.archive.read_bytes())
        prepare(archive, target, destination, 'PRIVATE_TASK_GOAL', acknowledge_private_history=True)
        return root, destination

    def snapshot(self):
        return {str(p.relative_to(self.config)): (p.read_bytes(), p.stat().st_mode)
                for p in self.config.rglob('*') if p.is_file() and not p.is_symlink()}

    def test_cli_lists_verified_migration_recovery_and_direct_tasks_without_content_or_calls(self):
        from workledger.saved_tasks import list_prepared
        for index, kind in enumerate(('migration','recovery','direct'), 1):
            root, _ = self.task(str(index)*12, target=('gemini','hermes','codex')[index-1], kind=kind)
            os.utime(root, (index, index))
        before = self.snapshot()
        with patch('workledger.native_continuation._run_native', side_effect=AssertionError('model')), \
             patch('workledger.native_session_auto._stores', side_effect=AssertionError('source stores')), \
             patch('workledger.native_continuation.run', side_effect=AssertionError('native call')), \
             patch('workledger.continuation_clients.native_key', side_effect=AssertionError('credential read')):
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main(['continue','list','--json']), 0)
            result = json.loads(output.getvalue())
            self.assertEqual(result, list_prepared())
        self.assertEqual([t['target'] for t in result['tasks']], ['codex','hermes','gemini'])
        self.assertEqual([t['kind'] for t in result['tasks']], ['direct','recovery','migration'])
        self.assertTrue(all(t['status'] == 'VERIFIED_PENDING_CONTINUATION' for t in result['tasks']))
        self.assertNotIn('PRIVATE_', output.getvalue())
        self.assertEqual(result['model_calls'], 0)
        self.assertEqual(self.snapshot(), before)

    def test_missing_config_is_read_only_and_does_not_create_a_registry(self):
        from workledger.saved_tasks import list_prepared
        self.assertEqual(list_prepared()['tasks'], [])
        self.assertFalse(self.config.exists())

    def test_empty_wizard_path_selects_task_by_number_with_fresh_model_consent(self):
        root, destination = self.task()
        before = self.snapshot()
        answers = iter(['7','','1','no'])
        output = io.StringIO()
        with patch('workledger.native_continuation.run', side_effect=AssertionError('model')):
            result = wizard(lambda _:next(answers), out=output, base=self.config)
        self.assertEqual(result['destination'], str(destination))
        self.assertIn(root.name, output.getvalue())
        self.assertIn('Verified pending task for gemini', output.getvalue())
        self.assertNotIn('PRIVATE_TASK_GOAL', output.getvalue())
        self.assertEqual(self.snapshot(), before)

    def test_explicit_path_does_not_scan_the_default_store(self):
        root, destination = self.task()
        answers = iter([str(root),'no'])
        with patch('workledger.saved_tasks.list_prepared', side_effect=AssertionError('catalog scan')):
            self.assertEqual(pending_prompt(lambda _:next(answers), io.StringIO())['destination'],str(destination))

    def test_corrupt_edited_and_attempted_tasks_are_not_offered_and_errors_do_not_leak_content(self):
        from workledger.saved_tasks import list_prepared
        _, edited = self.task('1'*12)
        (edited/'workspace/README.md').write_text('PRIVATE_USER_EDIT')
        _, attempted = self.task('2'*12)
        (attempted/'evidence').mkdir()
        _, corrupt = self.task('3'*12)
        (corrupt/'OWL_CONTINUATION.json').write_text('PRIVATE_CORRUPT_CONTENT')
        _, valid = self.task('4'*12)
        before = self.snapshot()
        result = list_prepared()
        self.assertEqual([t['destination'] for t in result['tasks']], [str(valid)])
        self.assertEqual(len(result['issues']), 3)
        self.assertNotIn('PRIVATE_', json.dumps(result))
        self.assertEqual(self.snapshot(), before)

    def test_symlinked_store_intermediate_layout_and_candidate_are_not_followed(self):
        from workledger.saved_tasks import list_prepared
        root, _ = self.task()
        (root.parent/('run-'+'b'*12)).symlink_to(root, target_is_directory=True)
        linked = root.parent/('run-'+'c'*12); linked.mkdir()
        (linked/'continuation').symlink_to(root/'continuation', target_is_directory=True)
        self.assertEqual(len(list_prepared()['tasks']), 1)
        store = self.config/'transfers'; store.rename(self.config/'original')
        store.symlink_to(self.config/'original', target_is_directory=True)
        with self.assertRaisesRegex(ValueError, 'symlink|normal directory'):
            list_prepared()

    def test_verification_and_entry_limits_are_explicit_and_do_not_scan_arbitrary_folders(self):
        from workledger.saved_tasks import list_prepared
        for index in range(3):
            self.task(str(index)*12)
        (self.config/'transfers/unrelated').mkdir()
        with patch('workledger.saved_tasks.MAX_CANDIDATES', 1):
            result = list_prepared()
        self.assertEqual(len(result['tasks']), 1)
        self.assertFalse(result['scan_complete'])
        self.assertIn('TASK_SCAN_LIMIT', {i['code'] for i in result['issues']})
        with patch('workledger.saved_tasks.MAX_ENTRIES', 1):
            self.assertFalse(list_prepared()['scan_complete'])

    def test_selection_is_reverified_if_workspace_changes_after_listing(self):
        _, destination = self.task()
        def answer(prompt):
            if prompt.startswith('Prepared continuation'): return ''
            if prompt.startswith('Saved task number'):
                (destination/'workspace/README.md').write_text('PRIVATE_USER_EDIT')
                return '1'
            self.fail('Model prompt must not be reached after a workspace change')
        with patch('workledger.native_continuation.run', side_effect=AssertionError('model')):
            with self.assertRaisesRegex(ValueError, 'changed'):
                pending_prompt(answer, io.StringIO())
        self.assertEqual((destination/'workspace/README.md').read_text(),'PRIVATE_USER_EDIT')

    def test_catalog_selection_requires_fresh_model_and_write_approvals(self):
        _, destination = self.task(target='claude')
        answers = iter(['','1','YES','no'])
        with patch('workledger.native_continuation.run',return_value={'status':'NEEDS_NATIVE_CLI_LOGIN','target':'claude'}) as run:
            pending_prompt(lambda _:next(answers),io.StringIO())
        self.assertEqual(run.call_args.args[1], destination)
        self.assertTrue(run.call_args.kwargs['approve_model_call'])
        self.assertFalse(run.call_args.kwargs['approve_workspace_write'])

    def test_unsafe_and_oversized_metadata_are_not_opened_and_scan_limits_are_explicit(self):
        from workledger.saved_tasks import list_prepared
        _, destination = self.task()
        manifest = destination/'OWL_CONTINUATION.json'
        manifest.unlink(); os.mkfifo(manifest)
        with patch('workledger.native_continuation.inspect_pending', side_effect=AssertionError('unsafe read')):
            self.assertEqual(list_prepared()['tasks'], [])
        manifest.unlink(); manifest.write_bytes(b'x'*100)
        with patch('workledger.saved_tasks.MAX_MANIFEST_BYTES', 99), \
             patch('workledger.native_continuation.inspect_pending', side_effect=AssertionError('oversized read')):
            result = list_prepared()
        self.assertFalse(result['scan_complete'])
        self.assertEqual(result['issues'][0]['code'], 'PREPARATION_SCAN_LIMIT')

    def test_automatic_tree_verification_has_entry_and_byte_budgets(self):
        from workledger.saved_tasks import list_prepared
        self.task()
        for budget in ('MAX_VERIFY_ENTRIES','MAX_VERIFY_BYTES'):
            with patch('workledger.saved_tasks.'+budget, 1), \
                 patch('workledger.native_continuation.inspect_pending', side_effect=AssertionError('unbounded verification')):
                result = list_prepared()
            self.assertEqual(result['tasks'], [])
            self.assertFalse(result['scan_complete'])
            self.assertEqual(result['issues'][0]['code'], 'PREPARATION_SCAN_LIMIT')

    def test_forged_summary_cannot_return_private_text_as_a_history_count(self):
        from workledger.saved_tasks import list_prepared
        from workledger.native_continuation import inspect_pending
        _, destination = self.task()
        file = destination/'OWL_CONTINUATION.json'
        original = json.loads(file.read_text())
        for field, value in [('sessions','PRIVATE_FORGED_COUNT'),('sessions',1),
                             ('visible_messages','PRIVATE_FORGED_COUNT'),('visible_messages',1)]:
            data = {**original, field:value}; file.write_text(json.dumps(data))
            result = list_prepared()
            self.assertEqual(result['tasks'], [])
            self.assertNotIn('PRIVATE_', json.dumps(result))
            with self.assertRaisesRegex(ValueError, 'history counts changed'):
                inspect_pending(destination)

    def test_cancellation_and_empty_list_never_ask_for_a_model_or_modify_preparations(self):
        answers = iter([''])
        with self.assertRaisesRegex(ValueError, 'no reusable'):
            pending_prompt(lambda _:next(answers), io.StringIO())
        self.task(); before = self.snapshot()
        answers = iter(['','q'])
        with self.assertRaisesRegex(ValueError, 'cancelled'):
            pending_prompt(lambda _:next(answers), io.StringIO())
        self.assertEqual(before, self.snapshot())


if __name__ == '__main__':
    unittest.main()
