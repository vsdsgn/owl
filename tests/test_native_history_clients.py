"""QA acceptance must not confuse attempted reads or empty native exits with proof."""
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import select
import tomllib
import unittest
from unittest.mock import patch
import subprocess

from native_history_clients import prepare_client, verify_events, run_bounded
from process_timeout_fixture import ready_wrapper


class NativeHistoryClientTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='owl-history-clients-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.workspace = self.root / 'project'
        self.workspace.mkdir()

    def test_gemini_isolated_config_and_exact_file_policy(self):
        with patch.dict(os.environ, {'GEMINI_API_KEY': 'do-not-inherit',
                                    'GOOGLE_CLOUD_PROJECT': 'do-not-inherit',
                                    'GOOGLE_APPLICATION_CREDENTIALS': '/not/a/test/file'}):
            command, env = prepare_client('gemini', self.root, self.workspace, 'Continue')
        for key in ('GEMINI_API_KEY', 'GOOGLE_CLOUD_PROJECT', 'GOOGLE_APPLICATION_CREDENTIALS'):
            self.assertNotIn(key, env)
        self.assertNotEqual(env['HOME'], str(Path.home()))
        config = json.loads((Path(env['GEMINI_CLI_HOME']) / '.gemini' / 'settings.json').read_text())
        self.assertEqual(config['mcpServers'], {})
        self.assertEqual(config['general']['maxAttempts'], 1)
        self.assertIn('stream-json', command)
        self.assertEqual(command[command.index('--model') + 1], 'gemini-3.8-flash')
        rules = tomllib.loads((self.root / 'gemini-policy.toml').read_text())['rule']
        self.assertEqual(rules[0]['decision'], 'deny')
        read = re.compile(rules[1]['argsPattern'])
        edit = re.compile(rules[2]['argsPattern'])
        for name in ('tickets.py', './tickets.py', str(self.workspace / 'tickets.py')):
            self.assertIsNotNone(edit.search(json.dumps({'file_path': name})))
        for name in ('../tickets.py', str(self.root / 'tickets.py'), 'TASKS.md',
                     '.env', 'tickets.py.bak', 'a/../tickets.py'):
            self.assertIsNone(edit.search(json.dumps({'file_path': name})))
        self.assertIsNotNone(read.search(json.dumps({'file_path': 'OWL_PROJECT_HISTORY.json'})))
        self.assertIsNone(read.search(json.dumps({'file_path': '/etc/passwd'})))

    def test_opencode_has_no_credentials_and_only_fixture_permissions(self):
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'do-not-inherit',
                                    'OPENCODE_CONFIG_CONTENT': 'do-not-inherit'}):
            command, env = prepare_client('opencode', self.root, self.workspace, 'Continue')
        self.assertNotIn('OPENAI_API_KEY', env)
        self.assertIn('--pure', command)
        self.assertIn('opencode/beam-free', command)
        policy = json.loads(env['OPENCODE_CONFIG_CONTENT'])['permission']
        self.assertEqual(policy['*'], 'deny')
        self.assertEqual(policy['edit']['*'], 'deny')
        self.assertEqual(policy['edit'][str(self.workspace / 'tickets.py')], 'allow')
        self.assertEqual(policy['edit'][str(self.workspace / 'tickets.py').lstrip('/')], 'allow')
        self.assertEqual(policy['read'][str(self.workspace / 'OWL_PROJECT_HISTORY.json').lstrip('/')], 'allow')
        self.assertNotIn('TASKS.md', policy['edit'])

    def test_permissions_use_physical_workspace_path(self):
        alias = self.root / 'alias'
        alias.symlink_to(self.workspace, target_is_directory=True)
        _, env = prepare_client('opencode', self.root, alias, 'Continue')
        permissions = json.loads(env['OPENCODE_CONFIG_CONTENT'])['permission']
        self.assertIn(str(self.workspace / 'tickets.py'), permissions['edit'])
        self.assertNotIn(str(alias / 'tickets.py'), permissions['edit'])

    def test_explicit_gemini_key_stays_out_of_files_and_command(self):
        with patch.dict(os.environ, {'OWL_TEST_KEY': 'synthetic-not-a-real-key'}):
            command, env = prepare_client('gemini', self.root, self.workspace, 'Continue',
                                          gemini_api_key_env='OWL_TEST_KEY')
        self.assertEqual(env['GEMINI_API_KEY'], 'synthetic-not-a-real-key')
        self.assertNotIn('synthetic-not-a-real-key', repr(command))
        for file in self.root.rglob('*'):
            if file.is_file():
                self.assertNotIn(b'synthetic-not-a-real-key', file.read_bytes())

    @unittest.skipUnless(shutil.which('node'), 'Node required by Gemini CLI')
    def test_native_key_bridge_restores_isolated_child_env_without_printing_key(self):
        core = self.root / 'native-core.mjs'
        core.write_text("export async function loadApiKey() { "
                        "if (process.env.HOME !== '/native/auth/home' || process.env.GEMINI_CLI_HOME) "
                        "throw new Error('wrong native storage location'); "
                        "return 'synthetic-private-value'; }")
        child = self.root / 'child.mjs'
        child.write_text("if (process.env.GEMINI_API_KEY !== 'synthetic-private-value' || "
                         "process.env.HOME !== '/isolated/child/home' || "
                         "process.env.GEMINI_CLI_HOME !== '/isolated/profile') process.exit(3); "
                         "console.log('CHILD_AUTH_AND_ISOLATION_OK');")
        loader = Path(__file__).with_name('gemini_native_key.mjs')
        command = ['node', str(loader), str(core), '/native/auth/home', 'node', str(child)]
        env = {**os.environ, 'HOME': '/isolated/child/home', 'GEMINI_CLI_HOME': '/isolated/profile'}
        result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), 'CHILD_AUTH_AND_ISOLATION_OK')
        self.assertNotIn('synthetic-private-value', result.stdout + result.stderr + repr(command))
        # Loader failures must not expose credential-bearing error messages or run the child.
        core.write_text("export async function loadApiKey() { throw new Error('synthetic-private-value'); }")
        result = subprocess.run(command, env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stdout, '')
        self.assertNotIn('synthetic-private-value', result.stderr)

    def test_native_key_bridge_is_explicit_and_cannot_mix_credential_sources(self):
        core = self.root / 'core.mjs'
        core.write_text('export async function loadApiKey() { return null; }')
        command, env = prepare_client('gemini', self.root, self.workspace, 'Continue',
                                      gemini_native_core=str(core))
        self.assertEqual(command[0], 'node')
        self.assertIn(str(core), command)
        self.assertNotIn('GEMINI_API_KEY', env)
        with self.assertRaisesRegex(ValueError, 'one explicit'):
            prepare_client('gemini', self.root, self.workspace, 'Continue',
                           gemini_native_core=str(core), gemini_api_key_env='EXPLICIT_KEY')

    def gemini_events(self):
        return [{'type': 'tool_use', 'tool_name': 'read_file', 'tool_id': 'r1',
                 'parameters': {'file_path': str(self.workspace / 'OWL_PROJECT_HISTORY.json')}},
                {'type': 'tool_result', 'tool_id': 'r1', 'status': 'success'},
                {'type': 'result', 'status': 'success'}]

    def test_gemini_requires_correlated_successful_history_read_and_completion(self):
        good = self.gemini_events()
        self.assertTrue(verify_events('gemini', good, self.workspace))
        for mutation in ('denied', 'different_id', 'wrong_path', 'no_completion', 'provider_error'):
            events = self.gemini_events()
            if mutation == 'denied':
                events[1]['status'] = 'error'
            elif mutation == 'different_id':
                events[1]['tool_id'] = 'other'
            elif mutation == 'wrong_path':
                events[0]['parameters']['file_path'] = '/other/OWL_PROJECT_HISTORY.json'
            elif mutation == 'no_completion':
                events.pop()
            else:
                events.append({'type': 'error'})
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                verify_events('gemini', events, self.workspace)

    def test_opencode_requires_completed_read_and_stop_not_just_tool_call(self):
        event = {'type': 'tool_use', 'part': {'tool': 'read', 'state': {
            'status': 'completed', 'input': {'filePath': str(self.workspace / 'OWL_PROJECT_HISTORY.json')}}}}
        finish = {'type': 'step_finish', 'part': {'reason': 'stop'}}
        self.assertTrue(verify_events('opencode', [event, finish], self.workspace))
        for status in ('pending', 'running', 'error'):
            event['part']['state']['status'] = status
            with self.assertRaises(ValueError):
                verify_events('opencode', [event, finish], self.workspace)
        event['part']['state']['status'] = 'completed'
        with self.assertRaises(ValueError):
            verify_events('opencode', [event], self.workspace)
        with self.assertRaises(ValueError):
            verify_events('opencode', [event, finish, {'type': 'error'}], self.workspace)

    @unittest.skipUnless(os.name == 'posix', 'POSIX process groups')
    def test_timeout_kills_wrapper_children(self):
        with ready_wrapper(self.root) as (command, spawn, reader), \
                patch.object(subprocess, 'Popen', side_effect=spawn), \
                (self.root / 'log').open('wb') as log:
            with self.assertRaises(subprocess.TimeoutExpired):
                run_bounded(command, self.workspace, None, log, log, 0.3)
            self.assertTrue(select.select([reader], [], [], 5)[0], 'child survived timeout')
            self.assertEqual(os.read(reader, 1), b'', 'child still holds its liveness pipe')


if __name__ == '__main__':
    unittest.main()
