"""Real OS exec refusal is recoverable; post-start uncertainty never is.

These are local kernel/process regressions, not real-model acceptance.
"""
import errno
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from workledger.continuation_clients import invoke, NativeSpawnError
from workledger.native_continuation import prepare, run, inspect_pending
from workledger.quickstart import pending_prompt
from workledger.unified_transfer import export_transfer


@unittest.skipUnless(os.name == 'posix', 'POSIX native process launcher')
class NativeSpawnRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='owl-spawn-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.project = self.root / 'source'
        self.project.mkdir()
        (self.project / 'code.py').write_text('value = 1\n')
        home = self.root / 'home'
        home.mkdir()
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        self.client = self.bin / 'opencode'
        self.client.write_text('not an executable format\n')
        self.client.chmod(0o700)
        env = {'HOME': str(home), 'PATH': str(self.bin),
               'XDG_DATA_HOME': str(home / 'data'), 'GEMINI_CLI_HOME': str(home / 'gemini'),
               'HERMES_HOME': str(home / 'hermes'), 'CODEX_HOME': str(home / 'codex')}
        scoped = patch.dict(os.environ, env, clear=True)
        scoped.start()
        self.addCleanup(scoped.stop)
        self.archive = self.root / 'source.owltransfer'
        self.destination = self.root / 'run'
        with patch('workledger.native_session_auto._stores', return_value={
                'codex': home / 'codex', 'claude': home / 'claude'}):
            export_transfer(self.project, self.archive, 'Continue', acknowledge_private_history=True)
        prepare(self.archive, 'opencode', self.destination, 'Continue', acknowledge_private_history=True)

    def test_real_exec_refusal_then_fresh_approval_recovers_without_replacing_diagnostics(self):
        source_bytes = self.archive.read_bytes()
        result = run(self.archive, self.destination, approve_model_call=True)
        self.assertEqual(result['status'], 'NATIVE_CLIENT_SETUP_REQUIRED')
        self.assertEqual(result['os_errno'], errno.ENOEXEC)
        self.assertFalse(result['native_process_started'])
        self.assertFalse(result['provider_call_attempted'])
        self.assertEqual(result['model_calls'], 0)
        diagnostic = Path(result['setup_evidence'])
        retained = {p.name: p.read_bytes() for p in diagnostic.iterdir() if p.is_file()}
        self.assertTrue({'receipt.json', 'stdout.log', 'stderr.log'} <= set(retained))
        self.assertEqual(stat.S_IMODE(diagnostic.parent.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((diagnostic / 'receipt.json').stat().st_mode), 0o600)
        self.assertFalse((self.destination / 'evidence').exists())
        self.assertEqual(inspect_pending(self.root)['status'], 'VERIFIED_PENDING_CONTINUATION')
        replies = iter([str(self.root), 'no'])
        with patch('workledger.native_continuation._run_native') as model:
            pending_prompt(lambda _: next(replies), io.StringIO())
            model.assert_not_called()
        self.client.write_text('#!' + sys.executable + '\nimport json\n'
                               'print(json.dumps({"type":"text","part":{"text":"offline fixture"}}))\n'
                               'print(json.dumps({"type":"step_finish","part":{"reason":"stop"}}))\n')
        replies = iter([str(self.root), 'YES', 'no'])
        recovered = pending_prompt(lambda _: next(replies), io.StringIO())
        self.assertEqual(recovered['status'], 'NATIVE_AGENT_RESPONDED')
        self.assertEqual(self.archive.read_bytes(), source_bytes)
        self.assertEqual((self.project / 'code.py').read_text(), 'value = 1\n')
        self.assertEqual(retained, {p.name: p.read_bytes() for p in diagnostic.iterdir() if p.is_file()})
        with self.assertRaises(FileExistsError):
            inspect_pending(self.root)

    def test_repeated_exec_refusals_keep_separate_private_evidence(self):
        paths = []
        for _ in range(2):
            result = run(self.archive, self.destination, approve_model_call=True)
            paths.append(result['setup_evidence'])
        self.assertNotEqual(*paths)
        for path in paths:
            receipt = json.loads((Path(path) / 'receipt.json').read_text())
            self.assertFalse(receipt['provider_call_attempted'])
        self.assertEqual(inspect_pending(self.root)['target'], 'opencode')

    def test_wait_oserror_is_not_classified_as_exec_refusal_or_unlocked(self):
        with patch('workledger.continuation_clients.subprocess.Popen') as process:
            process.return_value.wait.side_effect = OSError(errno.EIO, 'post-start uncertainty')
            with self.assertRaises(OSError) as stopped:
                run(self.archive, self.destination, approve_model_call=True)
        self.assertNotIsInstance(stopped.exception, NativeSpawnError)
        self.assertTrue((self.destination / 'evidence').exists())
        self.assertEqual(list(self.destination.glob('setup-failure-*')), [])
        with self.assertRaises(FileExistsError):
            inspect_pending(self.root)

    def test_ambiguous_constructor_errors_never_unlock_preparation(self):
        for index, error in enumerate((OSError(errno.EIO, 'unknown launch state', 'opencode'),
                                       OSError(errno.EACCES, 'other file failed', 'unrelated-file'))):
            with self.subTest(error=error):
                destination = self.root / f'unknown-{index}'
                prepare(self.archive, 'opencode', destination, 'Continue', acknowledge_private_history=True)
                with patch('workledger.continuation_clients.subprocess.Popen', side_effect=error):
                    with self.assertRaises(OSError) as stopped:
                        run(self.archive, destination, approve_model_call=True)
                self.assertNotIsInstance(stopped.exception, NativeSpawnError)
                self.assertTrue((destination / 'evidence').exists())
                with self.assertRaises(FileExistsError):
                    inspect_pending(destination)

    def test_timeout_is_attempted_and_never_becomes_recoverable_setup(self):
        with patch('workledger.native_continuation._run_native',
                   side_effect=subprocess.TimeoutExpired(['fixture'], 10)):
            result = run(self.archive, self.destination, approve_model_call=True)
        self.assertEqual(result['status'], 'NATIVE_AGENT_TIMED_OUT')
        self.assertTrue(result['provider_call_attempted'])
        self.assertEqual(list(self.destination.glob('setup-failure-*')), [])
        with self.assertRaises(FileExistsError):
            inspect_pending(self.root)

    def test_failed_evidence_retention_leaves_attempt_marker_closed(self):
        with patch.object(Path, 'rename', side_effect=OSError(errno.EIO, 'retention failed')):
            with self.assertRaises(OSError):
                run(self.archive, self.destination, approve_model_call=True)
        self.assertTrue((self.destination / 'evidence/receipt.json').is_file())
        with self.assertRaises(FileExistsError):
            inspect_pending(self.root)

    def test_spawn_diagnostic_excludes_command_environment_and_private_os_messages(self):
        private = 'private-path-or-secret-value'
        with patch('workledger.continuation_clients.subprocess.Popen',
                   side_effect=OSError(errno.EACCES, private, 'opencode')):
            result = run(self.archive, self.destination, approve_model_call=True)
        self.assertNotIn(private, json.dumps(result))
        self.assertNotIn(private, (Path(result['setup_evidence']) / 'receipt.json').read_text())

    @unittest.skipUnless(sys.platform == 'linux', 'Linux per-string execve environment limit')
    def test_real_linux_e2big_is_pre_execution_and_never_runs_child(self):
        marker = self.root / 'unexpected-child'
        with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
            with self.assertRaises(NativeSpawnError) as stopped:
                invoke([sys.executable, '-c', f'open({str(marker)!r}, "w").close()'],
                       {'OVERSIZED_TEST_VALUE': 'x' * (os.sysconf('SC_PAGE_SIZE') * 32)},
                       self.root, out, err, 10)
        self.assertEqual(stopped.exception.errno, errno.E2BIG)
        self.assertFalse(marker.exists())
