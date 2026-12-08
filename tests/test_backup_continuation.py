"""A sealed backup alone can recover a private saved task without inference."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workledger.native_continuation import from_backup, inspect_pending, SUPPORTED
from workledger.public_cli import main
from workledger.quickstart import wizard, pending_prompt, restore_prompt
from workledger.secure_backup import backup, seal_bytes

PASSWORD = 'Synthetic recovery test passphrase 2026!'
HISTORY = 'The private history-only acceptance criterion.'


@unittest.skipUnless(importlib.util.find_spec('cryptography'), 'secure extra required')
class BackupContinuationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='owl-backup-recovery-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        source = self.root/'source'; source.mkdir()
        (source/'code.py').write_bytes(b'def work(): return 3\n')
        (source/'TASKS.md').write_text('- [ ] Finish the agreed task\n')
        store = self.root/'sessions'; store.mkdir()
        rows = [{'type': 'session_meta', 'payload': {'cwd': str(source)}},
                {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                 'content': [{'type': 'input_text', 'text': HISTORY}]}}]
        (store/'unit.jsonl').write_text('\n'.join(json.dumps(row) for row in rows)+'\n')
        self.sealed = self.root/'only-backup.owlsealed'
        with patch('workledger.native_session_auto._stores', return_value={
                'codex': store, 'claude': self.root/'empty-claude'}):
            backup(source, self.sealed, 'Original task', PASSWORD, acknowledge_private_history=True)
        self.encrypted = self.sealed.read_bytes()
        # Original paths disappear. Recovery must depend solely on the backup.
        source.rename(self.root/'unavailable-source')
        store.rename(self.root/'unavailable-sessions')

    def recover(self, destination, **kwargs):
        return from_backup(self.sealed, 'gemini', destination, 'Finish the agreed task', PASSWORD,
                           acknowledge_private_history=True, **kwargs)

    def test_backup_alone_restores_history_and_pending_layout_for_all_five_agents(self):
        with patch('workledger.native_session_auto.discover', side_effect=AssertionError('source scan')), \
                patch('workledger.native_continuation._run_native') as native, \
                patch('workledger.continuation_clients.native_key') as keys, \
                patch('workledger.connect_manager.check_native_auth') as auth:
            for target in SUPPORTED:
                output = self.root/target
                result = from_backup(self.sealed, target, output, 'Continue the agreed task', PASSWORD,
                                     acknowledge_private_history=True)
                self.assertEqual(result['status'], 'ENCRYPTED_BACKUP_TO_PENDING_TASK_PREPARED')
                self.assertFalse(result['provider_call_attempted'])
                self.assertEqual(result['model_calls'], 0)
                self.assertEqual(result['network_calls'], 0)
                self.assertEqual(inspect_pending(output)['target'], target)
                context = json.loads((output/'continuation/workspace/OWL_HANDOFF_CONTEXT.json').read_text())
                self.assertEqual(context['history'][0]['messages'][0]['content'], HISTORY)
                self.assertEqual((output/'continuation/workspace/code.py').read_bytes(), b'def work(): return 3\n')
                self.assertEqual(output.stat().st_mode & 0o777, 0o700)
                self.assertEqual((output/'source.owltransfer').stat().st_mode & 0o777, 0o600)
                self.assertFalse((output/'continuation/evidence').exists())
            native.assert_not_called(); keys.assert_not_called(); auth.assert_not_called()
        self.assertEqual(self.sealed.read_bytes(), self.encrypted)

    def test_wrong_password_and_tampering_create_no_plaintext_output(self):
        output = self.root/'new'
        for data, password in ((self.encrypted, PASSWORD+'wrong'),
                               (self.encrypted[:-1]+bytes([self.encrypted[-1] ^ 1]), PASSWORD)):
            self.sealed.write_bytes(data)
            with self.assertRaisesRegex(ValueError, 'wrong passphrase or tampered'):
                from_backup(self.sealed, 'codex', output, 'Continue', password,
                            acknowledge_private_history=True)
            self.assertFalse(output.exists())
            self.assertEqual(self.sealed.read_bytes(), data)

    def test_read_only_backup_location_needs_no_adjacent_plaintext_staging(self):
        directory = self.root/'read-only'; directory.mkdir()
        sealed = directory/'backup.owlsealed'; sealed.write_bytes(self.encrypted)
        sealed.chmod(0o400); directory.chmod(0o500)
        try:
            with patch('workledger.secure_backup._private_tmp', side_effect=AssertionError('source staging')):
                from_backup(sealed, 'codex', self.root/'recovered-read-only', 'Continue', PASSWORD,
                            acknowledge_private_history=True)
            self.assertEqual(list(directory.iterdir()), [sealed])
            self.assertEqual(sealed.read_bytes(), self.encrypted)
            self.assertEqual(inspect_pending(self.root/'recovered-read-only')['target'], 'codex')
        finally:
            directory.chmod(0o700)

    def test_authenticated_invalid_archive_and_prepare_failure_roll_back_only_new_output(self):
        invalid = self.root/'invalid.owlsealed'; invalid.write_bytes(seal_bytes(b'invalid archive', PASSWORD))
        output = self.root/'new'
        with self.assertRaises(ValueError):
            from_backup(invalid, 'codex', output, 'Continue', PASSWORD, acknowledge_private_history=True)
        self.assertFalse(output.exists())
        with patch('workledger.native_continuation.prepare', side_effect=OSError('storage unavailable')):
            with self.assertRaises(OSError): self.recover(output)
        self.assertFalse(output.exists())
        self.assertEqual(self.sealed.read_bytes(), self.encrypted)

    def test_existing_attempts_and_symlinks_are_never_overwritten_or_decrypted(self):
        existing = self.root/'prior'; existing.mkdir()
        (existing/'user-edit.py').write_text('preserve this work')
        linked = self.root/'linked'; linked.symlink_to(existing, target_is_directory=True)
        dangling = self.root/'dangling'; dangling.symlink_to(self.root/'absent')
        with patch('workledger.secure_backup._read_encrypted') as decrypt:
            for path in (existing, linked, dangling):
                with self.assertRaises((ValueError, FileExistsError)): self.recover(path)
            decrypt.assert_not_called()
        self.assertEqual((existing/'user-edit.py').read_text(), 'preserve this work')
        self.assertTrue(linked.is_symlink()); self.assertTrue(dangling.is_symlink())

    def test_consent_and_input_validation_precede_decryption(self):
        with patch('workledger.secure_backup._read_encrypted') as decrypt:
            for consent, target, goal in ((False, 'codex', 'Continue'),
                                          (True, 'paperclip', 'Continue'), (True, 'codex', '')):
                with self.assertRaises(ValueError):
                    from_backup(self.sealed, target, self.root/'new', goal, PASSWORD,
                                acknowledge_private_history=consent)
            decrypt.assert_not_called()

    def test_cli_requires_consent_before_password_and_refuses_model_flags(self):
        command = ['continue', 'from-backup', str(self.sealed), '--to', 'hermes',
                   '--destination', str(self.root/'cli'), '--goal', 'Continue']
        with patch('workledger.secure_backup._read_secret') as password, \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(command), 2)
            with self.assertRaises(SystemExit):
                main(command+['--acknowledge-private-history', '--approve-model-call'])
            password.assert_not_called()

    def test_cli_uses_hidden_password_and_returns_a_verifiable_saved_task(self):
        output = io.StringIO()
        with patch('workledger.secure_backup.getpass.getpass', return_value=PASSWORD) as secret, \
                contextlib.redirect_stdout(output), patch('workledger.native_continuation.run') as native:
            code = main(['continue', 'from-backup', str(self.sealed), '--to', 'hermes',
                         '--destination', str(self.root/'cli'), '--goal', 'Continue', '--acknowledge-private-history'])
        self.assertEqual(code, 0); secret.assert_called_once(); native.assert_not_called()
        self.assertEqual(inspect_pending(self.root/'cli')['target'], 'hermes')
        self.assertNotIn(PASSWORD, output.getvalue()); self.assertNotIn(HISTORY, output.getvalue())

    def test_wizard_recovery_and_later_decline_never_call_model_or_prompt_twice(self):
        answers = iter(['9', str(self.sealed), '5', 'Continue the original task', 'YES'])
        out = io.StringIO()
        with patch('workledger.native_continuation.run') as native, \
                patch('workledger.native_session_auto.discover', side_effect=AssertionError('source scan')):
            secret = unittest.mock.Mock(return_value=PASSWORD)
            result = wizard(lambda _: next(answers), secret, out, base=self.root/'config')
            secret.assert_called_once()
            output = Path(result['destination']).parent
            before = {str(p): p.read_bytes() for p in output.rglob('*') if p.is_file()}
            replies = iter([str(output), 'no'])
            checked = pending_prompt(lambda _: next(replies), io.StringIO())
            self.assertEqual(checked['target'], 'hermes')
            self.assertEqual(before, {str(p): p.read_bytes() for p in output.rglob('*') if p.is_file()})
            native.assert_not_called()
        self.assertNotIn(PASSWORD, out.getvalue()); self.assertNotIn(HISTORY, out.getvalue())
        self.assertIn('7. Run prepared task', out.getvalue())
        self.assertEqual(self.sealed.read_bytes(), self.encrypted)

    def test_wizard_cancel_and_missing_crypto_request_no_password(self):
        answers = iter([str(self.sealed), '3', 'Continue', 'no'])
        with patch('workledger.quickstart._output_parent') as output, \
                patch('workledger.secure_backup._cryptography', side_effect=RuntimeError('secure extra missing')), \
                patch('workledger.secure_backup._read_encrypted') as decrypt:
            secret = unittest.mock.Mock()
            with self.assertRaisesRegex(RuntimeError, 'secure extra missing'):
                restore_prompt(lambda _: str(self.sealed), secret, io.StringIO())
            secret.assert_not_called(); output.assert_not_called(); decrypt.assert_not_called()
        with patch('workledger.quickstart._output_parent') as output:
            with self.assertRaisesRegex(ValueError, 'no explicit confirmation'):
                restore_prompt(lambda _: next(answers), secret, io.StringIO())
            secret.assert_not_called(); output.assert_not_called()
