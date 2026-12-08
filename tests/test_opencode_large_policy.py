"""Large exact policies must survive Linux execve without broader grants."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

from workledger.continuation_clients import build
from qa_reverse_clients import restrict_source_write, TEST_FILE


class OpenCodeLargePolicyTests(unittest.TestCase):
    def workspace(self, root):
        workspace = root / 'workspace'
        workspace.mkdir()
        for n in range(600):
            (workspace / (f'module_{n:04}_' + 'x' * 60 + '.py')).write_text('pass\n')
        for name in ('AGENTS.md', 'OWL_HANDOFF_TASK.json'):
            (workspace / name).write_text('protected\n')
        (workspace / TEST_FILE).parent.mkdir(parents=True)
        (workspace / TEST_FILE).write_text('')
        return workspace

    def test_large_exact_policy_allows_real_process_spawn_and_keeps_private_grants(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name).resolve()
            workspace = self.workspace(root)
            for writable in (False, True):
                evidence = root / str(writable)
                evidence.mkdir()
                command, env = build('opencode', workspace, evidence, 'Continue', writable)
                # Former inline JSON exceeds Linux MAX_ARG_STRLEN before the
                # native executable can start, even if total ARG_MAX is larger.
                result = subprocess.run([sys.executable, '-I', '-c', 'print("started")'],
                                        env=env, cwd=workspace, capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), 'started')
                self.assertIn('--pure', command)
                self.assertNotIn('OPENCODE_CONFIG_CONTENT', env)
                self.assertEqual(env['OPENCODE_DISABLE_PROJECT_CONFIG'], 'true')
                policy = Path(env['OPENCODE_CONFIG'])
                self.assertTrue(policy.is_relative_to(evidence))
                self.assertGreater(policy.stat().st_size, 128 * 1024)
                self.assertEqual(stat.S_IMODE(policy.stat().st_mode), 0o600)
                permissions = json.loads(policy.read_text())['permission']
                self.assertEqual(permissions['*'], 'deny')
                self.assertEqual(permissions['read']['*'], 'deny')
                self.assertEqual(permissions['edit']['*'], 'deny')
                self.assertEqual(permissions['read']['OWL_HANDOFF_TASK.json'], 'allow')
                self.assertNotIn('AGENTS.md', permissions['edit'])
                self.assertNotIn('OWL_HANDOFF_TASK.json', permissions['edit'])
                expected = {p.name for p in workspace.glob('*.py')} | {TEST_FILE}
                self.assertEqual({p for p in expected if permissions['edit'].get(p) == 'allow'},
                                 expected if writable else set())

    def test_source_qa_narrows_file_policy_without_recreating_oversized_environment(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name).resolve()
            workspace = self.workspace(root)
            evidence = root / 'evidence'
            evidence.mkdir()
            _, env = build('opencode', workspace, evidence, 'Inspect', True)
            policy = Path(env['OPENCODE_CONFIG'])
            reads = json.loads(policy.read_text())['permission']['read']
            restrict_source_write('opencode', evidence, env)
            permissions = json.loads(policy.read_text())['permission']
            self.assertEqual(permissions['read'], reads)
            self.assertEqual(permissions['edit']['*'], 'deny')
            self.assertEqual({p for p, v in permissions['edit'].items() if v == 'allow'},
                             {TEST_FILE, './' + TEST_FILE, str(workspace / TEST_FILE),
                              str(workspace / TEST_FILE).lstrip('/')})
            self.assertNotIn('OPENCODE_CONFIG_CONTENT', env)
            self.assertEqual(stat.S_IMODE(policy.stat().st_mode), 0o600)
