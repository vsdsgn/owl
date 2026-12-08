"""Native wizard selections, credential-location isolation and process cleanup."""
import os
from pathlib import Path
import subprocess
import tempfile
import select
import unittest
from unittest.mock import patch
from qa_clean_migrate_continue import steps,live_environment
from workledger.native_continuation import _cli_args,_run_native
from process_timeout_fixture import ready_wrapper


class CodexClaudeWizardTests(unittest.TestCase):
    def test_plans_use_existing_file_and_no_unsupported_creation_prompt(self):
        for agent,selection in [('codex','2'),('claude','1')]:
            plan=steps(Path('/synthetic'),agent=agent)
            lookup=dict(plan)
            self.assertEqual(lookup['Recipient numbers'],'1,2')
            self.assertEqual(lookup['Continue in:'],selection)
            self.assertIn('in tickets.py',lookup['What should the new agent do?'])
            self.assertFalse(any('New file paths' in prompt for prompt,_ in plan))

    def test_commands_preserve_native_auth_and_restrict_execution_surfaces(self):
        codex=_cli_args('codex',Path('/workspace'),'Continue',Path('/evidence'),allow_write=True)
        self.assertIn('--ignore-user-config',codex)
        self.assertIn('--ephemeral',codex)
        self.assertIn('workspace-write',codex)
        claude=_cli_args('claude',Path('/workspace'),'Continue',Path('/evidence'),allow_write=True)
        for flag in ('--safe-mode','--restricted','--strict-mcp-config','--no-session-persistence'):
            self.assertIn(flag,claude)
        self.assertIn('Read,Glob,Grep,Edit,Write',claude)
        self.assertNotIn('Bash',claude)

    def test_native_auth_location_does_not_replace_source_home(self):
        from types import SimpleNamespace
        from workledger.native_session_auto import _stores
        for agent,key in [('codex','CODEX_HOME'),('claude','OWL_CLAUDE_AUTH_HOME')]:
            args=SimpleNamespace(agent=agent,codex_home=Path('/personal/codex'),
                                 claude_auth_home=Path('/personal/claude'),claude_config_dir=None)
            env=live_environment({'HOME':'/synthetic/source-home','PATH':os.environ['PATH']},args)
            self.assertEqual(env['HOME'],'/synthetic/source-home')
            self.assertEqual(env[key],'/personal/'+agent)
            self.assertNotIn('GEMINI_API_KEY',env)
            self.assertNotIn('OWL_GEMINI_AUTH_HOME',env)
            self.assertNotIn('CLAUDE_CONFIG_DIR',env)
            with patch.dict(os.environ,env):
                self.assertEqual(_stores()['codex'],Path('/synthetic/source-home/.codex/sessions'))

    @unittest.skipUnless(os.name=='posix','process groups required')
    def test_legacy_launcher_timeout_stops_wrapper_and_its_child(self):
        with tempfile.TemporaryDirectory(prefix='owl-legacy-timeout-') as temp:
            root=Path(temp)
            with ready_wrapper(root) as (command, spawn, reader), \
                    patch.object(subprocess, 'Popen', side_effect=spawn), \
                    (root/'log').open('wb') as log:
                with self.assertRaises(subprocess.TimeoutExpired):
                    _run_native(command,cwd=root,stdout=log,stderr=log,timeout=0.3)
                self.assertTrue(select.select([reader], [], [], 5)[0], 'child survived timeout')
                self.assertEqual(os.read(reader, 1), b'', 'child still holds its liveness pipe')
