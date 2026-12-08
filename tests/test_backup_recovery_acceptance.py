"""The recovery QA driver stays offline and its independent oracle detects loss."""
import contextlib
import importlib.util
import io
import json
import builtins
import runpy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from qa.rc_review import backup_recovery_acceptance as qa
import qa_clean_migrate_continue as driver


class RecoveryAcceptanceGuardTests(unittest.TestCase):
    def test_loss_text_check_runs_without_crypto_in_the_system_interpreter(self):
        original = builtins.__import__
        def guarded(name, *args, **kwargs):
            if name == 'cryptography' or name.startswith('cryptography.'):
                raise AssertionError('system interpreter must not need secure extra')
            return original(name, *args, **kwargs)
        with patch('builtins.__import__', side_effect=guarded):
            module = runpy.run_path(str(Path(qa.__file__).with_name('recovery_oracle.py')))
            module['check_loss_text']({'History redactions': 2},
                '  History redactions: 2\nzero does not mean lossless; no source rescan\n')

    def test_plans_restore_then_stop_without_execution_or_edit_approvals(self):
        for target, number in (('gemini', '3'), ('hermes', '5')):
            plan = qa.recovery_plan(Path('/only-backup.owlsealed'), target, 'private test fixture')
            self.assertEqual(plan[0], ('Choose:', '9'))
            self.assertEqual(dict(plan)['Prepare saved task for:'], number)
            self.assertEqual([value for _, value in plan].count('YES'), 1)
            self.assertFalse(any('Run native' in prompt or 'Allow' in prompt for prompt, _ in plan))

    def arguments(self, root):
        return ['qa', '--root', str(root), '--delivery', '/unused', '--sealed', '/unused.owlsealed',
                '--passphrase-file', '/unused-password', '--pty-driver', str(Path(driver.__file__))]

    def test_native_rejection_precedes_secret_read_installation_and_output_creation(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)/'new'
            with patch('sys.argv', self.arguments(root)+['--require-native-linux-x86_64']), \
                    patch.object(driver, 'require_runtime', side_effect=ValueError('QEMU rejected')), \
                    patch.object(qa, 'read_test_password') as secret, \
                    patch.object(qa.subprocess, 'run') as install:
                with self.assertRaisesRegex(ValueError, 'QEMU rejected'): qa.main()
            secret.assert_not_called(); install.assert_not_called(); self.assertFalse(root.exists())

    def test_model_flags_are_rejected_before_reading_any_input(self):
        for flag in ('--live', '--approve-model-call'):
            with patch('sys.argv', self.arguments('/unused')+[flag]), \
                    patch.object(qa, 'read_test_password') as secret, contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as stopped: qa.main()
            self.assertEqual(stopped.exception.code, 2); secret.assert_not_called()

    def test_test_password_file_must_be_private_regular_and_safe_for_hidden_pty_input(self):
        with tempfile.TemporaryDirectory() as name:
            path = Path(name)/'test-password'
            text = 'private synthetic fixture value'; path.write_text(text); path.chmod(0o600)
            self.assertEqual(qa.read_test_password(path), text)
            path.chmod(0o644)
            with self.assertRaises(ValueError): qa.read_test_password(path)
            path.chmod(0o600); path.write_text(text+'\nYES\n')
            with self.assertRaises(ValueError): qa.read_test_password(path)
            link = Path(name)/'linked'; link.symlink_to(path)
            with self.assertRaises(ValueError): qa.read_test_password(link)


@unittest.skipUnless(importlib.util.find_spec('cryptography'), 'secure extra required')
class RecoveryOracleTests(unittest.TestCase):
    def setUp(self):
        from workledger.secure_backup import backup
        from workledger.native_continuation import from_backup
        from qa.rc_review import recovery_oracle
        self.oracle = recovery_oracle
        self.tmp = tempfile.TemporaryDirectory(prefix='owl-recovery-oracle-'); self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name); source = self.root/'source'; source.mkdir()
        (source/'code.py').write_text('value = 1\n')
        store = self.root/'sessions'; store.mkdir()
        rows = [{'type': 'session_meta', 'payload': {'cwd': str(source)}},
                {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                 'content': [{'type': 'input_text', 'text': 'private fixture history'}]}}]
        (store/'unit.jsonl').write_text('\n'.join(json.dumps(row) for row in rows)+'\n')
        self.sealed = self.root/'backup.owlsealed'; self.recovery = self.root/'recovery'
        self.password = 'private synthetic QA fixture'
        with patch('workledger.native_session_auto._stores', return_value={
                'codex': store, 'claude': self.root/'empty'}):
            backup(source, self.sealed, 'Continue', self.password, acknowledge_private_history=True)
        from_backup(self.sealed, 'gemini', self.recovery, 'Continue', self.password,
                    acknowledge_private_history=True)

    def check(self):
        return self.oracle.check(self.sealed, self.recovery, self.password, 'gemini')

    def test_independent_oracle_accepts_exact_files_and_history(self):
        result = self.check()
        # Minimal portable export also supplies two project metadata files.
        self.assertEqual(result['exact_source_files'], 3)
        self.assertEqual(result['visible_messages'], 1)
        self.assertFalse(result['owl_imports'])

    def test_independent_oracle_rejects_source_edits_without_changing_them(self):
        path = self.recovery/'continuation/workspace/code.py'; path.write_text('user edit\n')
        with self.assertRaises(AssertionError): self.check()
        self.assertEqual(path.read_text(), 'user edit\n')

    def test_independent_oracle_rejects_changed_history(self):
        path = self.recovery/'continuation/workspace/OWL_HANDOFF_CONTEXT.json'
        context = json.loads(path.read_text()); context['history'][0]['messages'][0]['content'] = 'changed'
        path.write_text(json.dumps(context))
        with self.assertRaises(AssertionError): self.check()

    def test_independent_oracle_rejects_forged_loss_counter(self):
        path = self.recovery/'RECOVERY_REPORT.txt'
        path.write_text(path.read_text().replace('History redactions: 0', 'History redactions: 99'))
        with self.assertRaises(AssertionError): self.check()

    def test_independent_oracle_rejects_public_or_linked_report(self):
        path = self.recovery/'RECOVERY_REPORT.txt'; path.chmod(0o644)
        with self.assertRaises(AssertionError): self.check()
        path.chmod(0o600); saved = self.recovery/'saved-report'; path.rename(saved); path.symlink_to(saved)
        with self.assertRaises(AssertionError): self.check()

    def test_loss_view_checker_rejects_duplicate_counts_and_post_approval_display(self):
        counts = self.check()['loss_report']['recorded_counts']
        text = (self.recovery/'RECOVERY_REPORT.txt').read_text()
        prompt = 'Run native gemini model now?'
        self.oracle.check_loss_text(counts, text+prompt, before_prompt=prompt)
        for bad in (text+'  History redactions: 99\n'+prompt, prompt+'\n'+text):
            with self.assertRaises(AssertionError):
                self.oracle.check_loss_text(counts, bad, before_prompt=prompt)

    def test_loss_view_checker_rejects_missing_lossless_caveat(self):
        counts = self.check()['loss_report']['recorded_counts']
        text = (self.recovery/'RECOVERY_REPORT.txt').read_text().replace('zero does not mean lossless', '')
        with self.assertRaises(AssertionError): self.oracle.check_loss_text(counts, text)
