"""First-run continuation must disclose verified losses before model approval."""
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workledger.native_continuation import inspect_pending
from workledger.quickstart import continue_migrated, continue_prompt, run_unified_migration, _record_task_workspace
from workledger.secure_backup import backup
from workledger.unified_transfer import export_transfer


@unittest.skipUnless(importlib.util.find_spec('cryptography'), 'secure extra required')
class InitialContinuationLossTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='owl-first-losses-'); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name); self.library = self.root/'projects'; self.library.mkdir()
        self.project = self.library/'Example'; self.project.mkdir()
        (self.project/'code.py').write_text('value = 1\n')
        (self.project/'README.md').write_text('# Example project\n')
        (self.project/'.env').write_text('PRIVATE_FIXTURE=do-not-read')
        store = self.root/'claude'; store.mkdir()
        rows = [
            {'type': 'system', 'cwd': str(self.project), 'message': {'content': 'private system text'}},
            {'type': 'user', 'cwd': str(self.project), 'uuid': 'a', 'parentUuid': None,
             'message': {'role': 'user', 'content': 'private agreement sk-or-v1-aSecret1234567890'}},
            {'type': 'assistant', 'cwd': str(self.project), 'uuid': 'b', 'parentUuid': 'a',
             'message': {'role': 'assistant', 'content': [
                 {'type': 'text', 'text': 'private historical response'},
                 {'type': 'tool_use', 'name': 'Bash', 'id': 't', 'input': {'command': 'private tool'}}]}},
        ]
        (store/'unit.jsonl').write_text('\n'.join(json.dumps(row) for row in rows)+'\n')
        stores = patch('workledger.native_session_auto._stores', return_value={
            'claude': store, 'codex': self.root/'empty-codex'})
        stores.start(); self.addCleanup(stores.stop)
        self.password = 'Synthetic initial continuation password'

    def assert_losses(self, text):
        for line in ('Unsupported/private/ignored project entries: 1', 'History redactions: 1',
                     'Omitted history records or blocks: 2', 'zero does not mean lossless'):
            self.assertIn(line, text)
        for private in (self.password, 'private agreement', 'private historical response', 'PRIVATE_FIXTURE'):
            self.assertNotIn(private, text)

    def prepared_backup(self):
        destination = self.root/'migration'; (destination/'projects/backups').mkdir(parents=True)
        backup(self.project, destination/'projects/backups/Example.owlsealed', 'Continue', self.password,
               acknowledge_private_history=True)
        report = destination/'MIGRATION_REPORT.txt'; report.write_text('Existing verified migration report\n')
        report.chmod(0o600)
        return destination, report

    def test_main_migration_persists_verified_history_losses_before_model_approval(self):
        out = io.StringIO(); replies = iter(['', str(self.library), '2', 'YES', 'Continue'])
        def read(prompt):
            if prompt.startswith('Start a native model'):
                self.assert_losses(out.getvalue())
                root, = (self.root/'config/transfers').glob('run-*')
                self.assert_losses((root/'MIGRATION_REPORT.txt').read_text())
                return 'no'
            return next(replies)
        with patch('workledger.native_continuation.run', side_effect=AssertionError('model call')):
            result = run_unified_migration(read, lambda _: self.password, out,
                                          base=self.root/'config', continue_after=True)
        report = Path(result['report']); self.assert_losses(report.read_text())
        self.assertEqual(report.stat().st_mode & 0o777, 0o600)
        self.assertEqual(inspect_pending(result['destination'])['target'], 'codex')

    def test_direct_project_and_archive_show_losses_before_model_approval(self):
        archive = self.root/'project.owltransfer'
        export_transfer(self.project, archive, 'Continue', acknowledge_private_history=True)
        for source in (self.project, archive):
            with self.subTest(source=source.name):
                out = io.StringIO(); replies = iter([str(source), '1', 'Continue', 'YES', 'no'])
                def read(prompt):
                    if prompt.startswith('Run native '):
                        self.assert_losses(out.getvalue()); return 'no'
                    return next(replies)
                with patch('workledger.native_continuation.run', side_effect=AssertionError('model call')):
                    result = continue_prompt(read, out, base=self.root/('config-'+source.name))
                self.assertEqual(result['loss_summary']['history_redactions'], 1)

    def test_invalid_goal_leaves_verified_migration_retryable_before_decryption(self):
        destination, report = self.prepared_backup(); before = report.read_bytes()
        for goal in ('', 'x'*1001):
            with patch('workledger.secure_backup._read_encrypted') as decrypt:
                with self.assertRaisesRegex(ValueError, 'goal'):
                    continue_migrated(destination, {'projects': [{'name': 'Example'}]}, ['codex'],
                                      self.password, lambda _: goal, io.StringIO(), report=report)
                decrypt.assert_not_called()
            self.assertFalse((destination/'continuation').exists())
            self.assertEqual(report.read_bytes(), before)
        replies = iter(['Continue', 'no'])
        continue_migrated(destination, {'projects': [{'name': 'Example'}]}, ['codex'], self.password,
                          lambda _: next(replies), io.StringIO(), report=report)
        self.assertEqual(inspect_pending(destination)['target'], 'codex')

    def test_report_update_failure_keeps_saved_task_and_explains_where_to_open_it(self):
        destination, report = self.prepared_backup(); out = io.StringIO()
        with patch('workledger.quickstart._record_task_workspace', side_effect=OSError('disk full')), \
                patch('workledger.native_continuation.run') as run:
            with self.assertRaisesRegex(ValueError, 'report'):
                continue_migrated(destination, {'projects': [{'name': 'Example'}]}, ['codex'],
                                  self.password, lambda _: 'Continue', out, report=report)
            run.assert_not_called()
        self.assertIn('7. Run prepared task', out.getvalue())
        self.assertIn(str(destination/'continuation/run'), out.getvalue())
        self.assertEqual(inspect_pending(destination)['target'], 'codex')

    def test_report_append_rejects_public_file_without_modifying_it(self):
        report = self.root/'report.txt'; report.write_text('original'); report.chmod(0o644)
        with self.assertRaisesRegex(ValueError, 'private'):
            _record_task_workspace(report, self.root/'workspace')
        self.assertEqual(report.read_text(), 'original')

    @unittest.skipUnless(hasattr(os, 'mkfifo'), 'POSIX FIFO required')
    def test_report_fifo_is_refused_without_waiting_for_a_reader(self):
        # Use a subprocess deadline so a blocking open is a test failure, not a hung suite.
        import subprocess, sys
        fifo = self.root/'fifo'; os.mkfifo(fifo, 0o600)
        script = ('from workledger.quickstart import _record_task_workspace; from pathlib import Path; '
                  f'_record_task_workspace(Path({str(fifo)!r}),Path({str(self.root/"workspace")!r}))')
        result = subprocess.run([sys.executable, '-B', '-c', script],
                                cwd=Path(__file__).resolve().parents[1], capture_output=True, timeout=5)
        self.assertNotEqual(result.returncode, 0)
