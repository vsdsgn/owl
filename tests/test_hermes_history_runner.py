"""Hermes QA dispatch must deny effects before invoking native file tools."""
import json
import tempfile
import unittest
import os
import subprocess
import sys
import types
from unittest.mock import patch
from pathlib import Path

from hermes_history_runner import allowed_path
from native_history_clients import prepare_client, verify_events, metadata_environment


class HermesHistoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='owl-hermes-guards-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.workspace = self.root / 'workspace'
        self.workspace.mkdir()
        for name in ('tickets.py', 'AGENTS.md', 'OWL_PROJECT_HISTORY.json'):
            (self.workspace / name).write_text('synthetic')

    def test_only_native_read_and_single_file_write_are_allowed(self):
        for name in ('tickets.py', 'AGENTS.md', 'OWL_PROJECT_HISTORY.json'):
            self.assertEqual(allowed_path(self.workspace, 'read_file', {'path': name}),
                             self.workspace / name)
        self.assertEqual(allowed_path(self.workspace, 'write_file', {'path': 'tickets.py'}),
                         self.workspace / 'tickets.py')
        for name, args in [('terminal', {'command': 'anything'}),
                           ('search_files', {'path': '.'}),
                           ('patch', {'path': 'tickets.py'}),
                           ('write_file', {'path': 'AGENTS.md'}),
                           ('read_file', {'path': '../tickets.py'}),
                           ('read_file', {'path': '/etc/passwd'}),
                           ('read_file', {}), ('read_file', {'path': None})]:
            with self.subTest(name=name, args=args), self.assertRaises(ValueError):
                allowed_path(self.workspace, name, args)

    def test_symlink_to_outside_and_missing_files_are_denied(self):
        (self.workspace / 'tickets.py').unlink()
        (self.root / 'outside.py').write_text('original')
        (self.workspace / 'tickets.py').symlink_to(self.root / 'outside.py')
        for tool in ('read_file', 'write_file'):
            with self.assertRaises(ValueError):
                allowed_path(self.workspace, tool, {'path': 'tickets.py'})
        (self.workspace / 'tickets.py').unlink()
        with self.assertRaises(ValueError):
            allowed_path(self.workspace, 'write_file', {'path': 'tickets.py'})
        self.assertEqual((self.root / 'outside.py').read_text(), 'original')

    def test_hermes_requires_successful_history_read_and_persisted_session(self):
        event = {'type': 'tool_result', 'tool_name': 'read_file', 'status': 'success',
                 'path': str(self.workspace / 'OWL_PROJECT_HISTORY.json')}
        final = {'type': 'result', 'status': 'success', 'session_persisted': True}
        self.assertTrue(verify_events('hermes', [event, final], self.workspace))
        for status in ('error', 'denied'):
            with self.assertRaises(ValueError):
                verify_events('hermes', [{**event, 'status': status}, final], self.workspace)
        with self.assertRaises(ValueError):
            verify_events('hermes', [event, {**final, 'session_persisted': False}], self.workspace)
        with self.assertRaises(ValueError):
            verify_events('hermes', [{**event, 'path': '/other/OWL_PROJECT_HISTORY.json'}, final], self.workspace)

    def test_clean_hermes_profile_and_explicit_runtime(self):
        runtime = self.root / 'installed-runtime'
        (runtime / 'venv/bin').mkdir(parents=True)
        (runtime / 'venv/bin/python').touch()
        (runtime / 'run_agent.py').touch()
        command, env = prepare_client('hermes', self.root, self.workspace, 'Continue',
                                      hermes_runtime=str(runtime))
        self.assertEqual(command[0], str(runtime / 'venv/bin/python'))
        self.assertEqual(Path(env['HERMES_HOME']).parent, self.root)
        self.assertNotEqual(env['HOME'], str(Path.home()))
        self.assertNotIn('OPENAI_API_KEY', env)
        self.assertNotIn('GEMINI_API_KEY', env)
        self.assertEqual(env['OWL_HERMES_MODEL'], 'gemini-3.8-flash')
        settings = json.loads((Path(env['HERMES_HOME']) / 'config.yaml').read_text())
        self.assertFalse(settings['background_review']['enabled'])
        self.assertEqual(settings['agent']['api_max_retries'], 1)

    def test_cli_command_is_native_and_guard_bootstrap_fails_closed(self):
        runtime = self.root / 'runtime'
        (runtime / 'venv/bin').mkdir(parents=True)
        (runtime / 'venv/bin/python').touch()
        (runtime / 'run_agent.py').touch()
        (runtime / 'hermes').touch()
        command, env = prepare_client('hermes-cli', self.root, self.workspace, 'Continue',
                                      hermes_runtime=str(runtime))
        self.assertEqual(command[:3], [str(runtime / 'venv/bin/python'), str(runtime / 'hermes'), 'chat'])
        self.assertIn('--oneshot', command)
        self.assertIn('--safe-mode', command)
        self.assertNotIn('AIAgent', repr(command))
        marker = self.root / 'unguarded-cli-started'
        result = subprocess.run([sys.executable, '-c',
            f'from pathlib import Path; Path({str(marker)!r}).touch()'],
            env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 78)
        self.assertFalse(marker.exists())
        self.assertIn('guard startup failed', result.stderr)

    def test_cli_instrumentation_delegates_only_allowed_calls(self):
        from hermes_cli_instrumentation import install
        called = []
        def original(name, args, *a, **kw):
            called.append((name, args))
            return json.dumps({'content': 'native fixture response'})
        module = types.ModuleType('model_tools')
        module.handle_function_call = original
        module.get_tool_definitions = lambda *a, **kw: [
            {'function': {'name': name}} for name in ('read_file', 'write_file', 'terminal', 'patch')]
        events = self.root / 'events.jsonl'
        with patch.dict(sys.modules, {'model_tools': module}), patch.dict(os.environ, {
                'GEMINI_API_KEY': 'synthetic-key',
                'OWL_HERMES_QA_WORKSPACE': str(self.workspace),
                'OWL_HERMES_QA_EVENTS': str(events)}):
            install()
            self.assertEqual(os.environ['GOOGLEAPIS_API_KEY'], 'synthetic-key')
            self.assertEqual(os.environ['CUSTOM_BASE_URL'],
                             'https://generativelanguage.googleapis.com/v1beta/openai/')
            self.assertEqual([t['function']['name'] for t in module.get_tool_definitions()],
                             ['read_file', 'write_file'])
            module.handle_function_call('read_file', {'path': 'OWL_PROJECT_HISTORY.json'})
            module.handle_function_call('write_file', {'path': '../other.py'})
            module.handle_function_call('terminal', {'command': 'anything'})
        self.assertEqual(len(called), 1)
        self.assertEqual(called[0][1]['path'], str(self.workspace / 'OWL_PROJECT_HISTORY.json'))
        status = [json.loads(line).get('status') for line in events.read_text().splitlines()]
        self.assertEqual(status, [None, 'success', 'denied', 'denied'])

    def test_version_probe_drops_credentials_and_guard_injection(self):
        env = metadata_environment({'HOME': '/isolated', 'PATH': os.environ['PATH'],
            'PYTHONPATH': '/must/not/import', 'GEMINI_API_KEY': 'synthetic-key',
            'GOOGLEAPIS_API_KEY': 'synthetic-key', 'OWL_HERMES_QA_EVENTS': '/event'})
        self.assertEqual(set(env), {'HOME', 'PATH'})
        result = subprocess.run([sys.executable, '-c',
            'import os; assert not os.environ.get("PYTHONPATH"); '
            'assert not os.environ.get("GEMINI_API_KEY"); print("metadata-ok")'],
            env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout.strip(), 'metadata-ok')

    def test_cli_resume_requires_db_recall_in_same_session_without_tools(self):
        import sqlite3
        from hermes_cli_instrumentation import verify_resume
        path = self.root / 'state.db'
        with sqlite3.connect(path) as db:
            db.executescript('CREATE TABLE sessions(id TEXT); '
                'CREATE TABLE messages(id INTEGER,session_id TEXT,role TEXT,content TEXT);')
            db.execute('INSERT INTO sessions VALUES (?)', ('sid',))
            db.execute('INSERT INTO messages VALUES (1,?,?,?)', ('sid', 'assistant', 'saved-marker'))
        verify_resume(path, 'sid', 'saved-marker', 'saved-marker', [])
        with self.assertRaises(ValueError):
            verify_resume(path, 'sid', 'missing', 'missing', [])
        with self.assertRaises(ValueError):
            verify_resume(path, 'sid', 'saved-marker', 'saved-marker', [{'type': 'tool_result'}])
        with sqlite3.connect(path) as db:
            db.execute('INSERT INTO sessions VALUES (?)', ('different',))
        with self.assertRaises(ValueError):
            verify_resume(path, 'sid', 'saved-marker', 'saved-marker', [])


if __name__ == '__main__':
    unittest.main()
