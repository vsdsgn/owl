"""Auto migration can retain a real pending workspace without native inference."""
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from workledger.native_continuation import inspect_pending
from workledger.quickstart import pending_prompt, run_unified_migration
from workledger.library_migration import verify_library
from workledger.secure_backup import _cryptography

try:
    _cryptography()
    HAS_CRYPTO = True
except RuntimeError:
    HAS_CRYPTO = False


@unittest.skipUnless(HAS_CRYPTO, 'secure extra required')
class DeferredMigrationTests(unittest.TestCase):
    def check_target(self, target, selection):
        with tempfile.TemporaryDirectory(prefix='owl-deferred-migration-') as name:
            root = Path(name).resolve()
            project = root/'source/Project'; project.mkdir(parents=True)
            (project/'README.md').write_text('# Isolated unit fixture\n')
            (project/'code.py').write_text('value = 1\n')
            store = root/'sessions'; store.mkdir()
            session = store/'unit.jsonl'
            session.write_text('\n'.join(json.dumps(row) for row in [
                {'type': 'session_meta', 'payload': {'cwd': str(project)}},
                {'type': 'response_item', 'payload': {'type': 'message', 'role': 'user',
                 'content': [{'type': 'input_text', 'text': 'Private history requirement'}]}}
            ])+'\n')
            before = {p: p.read_bytes() for p in [session, *project.iterdir()]}
            config = root/'config'; password = 'Private offline unit test passphrase'
            answers = iter(['auto', '1', '3,5', 'YES', selection, 'Continue from history', 'no'])
            output = io.StringIO()

            def read(prompt):
                if prompt.startswith('Start a native model'):
                    transfer, = (config/'transfers').glob('run-*')
                    self.assertTrue((transfer/'continuation/run/OWL_CONTINUATION.json').is_file())
                    self.assertIn(str(transfer/'continuation/run/workspace'),
                                  (transfer/'MIGRATION_REPORT.txt').read_text())
                return next(answers)

            stores = {agent: root/('empty-'+agent) for agent in ('claude', 'gemini', 'opencode', 'hermes')}
            stores['codex'] = store
            with patch('workledger.native_session_auto._stores', return_value=stores), \
                    patch('workledger.native_continuation.run') as native, \
                    patch('workledger.continuation_clients.native_key') as credentials, \
                    patch('workledger.connect_manager.check_native_auth') as auth:
                result = run_unified_migration(read, lambda _: password, output,
                                               base=config, continue_after=True)
                transfer = Path(result['destination'])
                pending = inspect_pending(transfer)
                self.assertEqual(pending['target'], target)
                # The owner can inspect/decline the saved task again, without a
                # repeat transfer, secret prompt or new native invocation.
                retained = {p: p.read_bytes() for p in transfer.rglob('*') if p.is_file()}
                replies = iter([str(transfer), 'no'])
                checked = pending_prompt(lambda _: next(replies), io.StringIO())
                self.assertEqual(checked['status'], 'VERIFIED_PENDING_CONTINUATION')
                native.assert_not_called(); credentials.assert_not_called(); auth.assert_not_called()

            self.assertEqual(result['continuation']['status'], 'VERIFIED_NATIVE_CONTINUATION_WORKSPACE_READY')
            self.assertEqual(result['continuation']['model_calls'], 0)
            self.assertFalse(result['native_model_call_attempted'])
            self.assertEqual(result['network_calls'], 0)
            self.assertEqual(verify_library(transfer/'projects', password)['recipient_workspaces'], 2)
            self.assertEqual(retained, {p: p.read_bytes() for p in transfer.rglob('*') if p.is_file()})
            workspace = transfer/'continuation/run/workspace'
            context = json.loads((workspace/'OWL_HANDOFF_CONTEXT.json').read_text())
            self.assertEqual(context['history'][0]['messages'][0]['content'], 'Private history requirement')
            self.assertFalse((transfer/'continuation/run/evidence').exists())
            self.assertEqual(before, {p: p.read_bytes() for p in before})
            self.assertNotIn(password, output.getvalue())
            self.assertNotIn('Private history requirement', output.getvalue())
            self.assertIn('7. Run prepared task', output.getvalue())
            self.assertIn('cost and free quota are not verified', output.getvalue())

    def test_gemini_auto_defer_preserves_verified_history_and_saved_task(self):
        self.check_target('gemini', '1')

    def test_hermes_auto_defer_preserves_verified_history_and_saved_task(self):
        self.check_target('hermes', '2')
