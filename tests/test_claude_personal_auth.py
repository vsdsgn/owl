"""Personal native OAuth belongs to the child, never OWL source discovery."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from workledger.native_continuation import _native_environment, prepare, run
from workledger.unified_transfer import export_transfer


class ClaudePersonalAuthTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix='owl-claude-auth-')
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.home=self.root/'personal';self.home.mkdir()
        self.environment={'HOME':str(self.root/'source-home'),'PATH':os.environ['PATH'],'USER':'synthetic-owner',
                          'OWL_CLAUDE_AUTH_HOME':str(self.home),'ANTHROPIC_API_KEY':'synthetic-unselected',
                          'ANTHROPIC_BASE_URL':'https://unselected.invalid','CLAUDE_CODE_SUBAGENT_MODEL':'unselected'}

    def test_child_home_preserves_default_keychain_and_excludes_provider_overrides(self):
        with patch.dict(os.environ,self.environment,clear=True):
            env=_native_environment('claude')
            self.assertEqual(env['HOME'],str(self.home))
            self.assertEqual(env['USER'],'synthetic-owner')
            self.assertEqual(os.environ['HOME'],self.environment['HOME'])
            self.assertNotIn('CLAUDE_CONFIG_DIR',env)
            for name in ('ANTHROPIC_API_KEY','ANTHROPIC_BASE_URL','CLAUDE_CODE_SUBAGENT_MODEL'):
                self.assertNotIn(name,env)
            self.assertIsNone(_native_environment('codex'))

    def test_alternate_native_profile_is_only_forwarded_when_explicit(self):
        with patch.dict(os.environ,{**self.environment,'CLAUDE_CONFIG_DIR':str(self.home/'alternate')},clear=True):
            self.assertEqual(_native_environment('claude')['CLAUDE_CONFIG_DIR'],str(self.home/'alternate'))
        with patch.dict(os.environ,{'HOME':str(self.home)},clear=True):
            self.assertIsNone(_native_environment('claude'))

    def test_missing_auth_home_never_falls_back_to_ambient_api_credentials(self):
        with patch.dict(os.environ,{**self.environment,'OWL_CLAUDE_AUTH_HOME':str(self.root/'absent')},clear=True):
            with self.assertRaisesRegex(ValueError,'existing directory'):
                _native_environment('claude')

    def test_status_uses_selected_environment_and_discards_native_output(self):
        from workledger.connect_manager import check_native_auth
        env={'HOME':str(self.home),'PATH':os.environ['PATH']}
        with patch('workledger.connect_manager.shutil.which',return_value='/fake/claude'), \
             patch('workledger.connect_manager.subprocess.run',return_value=subprocess.CompletedProcess([],0)) as status:
            self.assertEqual(check_native_auth('claude',env=env)['status'],'native_cli_authenticated')
        self.assertEqual(status.call_args.kwargs['env'],env)
        self.assertEqual(status.call_args.kwargs['stdout'],subprocess.DEVNULL)
        self.assertEqual(status.call_args.kwargs['stderr'],subprocess.DEVNULL)

    def test_setup_block_then_call_use_identical_native_environment(self):
        project=self.root/'project';project.mkdir();(project/'task.py').write_text('pass\n')
        archive=self.root/'source.owltransfer';destination=self.root/'run'
        with patch('workledger.native_session_auto._stores',return_value={
                'claude':self.root/'empty-claude','codex':self.root/'empty-codex'}):
            export_transfer(project,archive,'Continue',acknowledge_private_history=True)
        prepare(archive,'claude',destination,'Continue',acknowledge_private_history=True)
        def execute(command,**kwargs):
            self.assertEqual(kwargs['env']['HOME'],str(self.home))
            self.assertNotIn('ANTHROPIC_API_KEY',kwargs['env'])
            kwargs['stdout'].write(b'Synthetic native answer')
            return subprocess.CompletedProcess(command,0)
        with patch.dict(os.environ,self.environment,clear=True), \
             patch('workledger.native_continuation.shutil.which',return_value='/fake/claude'), \
             patch('workledger.connect_manager.check_native_auth',side_effect=[
                 {'status':'native_cli_not_authenticated'},{'status':'native_cli_authenticated'}]) as status, \
             patch('workledger.native_continuation._run_native',side_effect=execute) as model:
            self.assertEqual(run(archive,destination,approve_model_call=True)['status'],'NEEDS_NATIVE_CLI_LOGIN')
            model.assert_not_called()
            self.assertFalse((destination/'evidence').exists())
            self.assertEqual(run(archive,destination,approve_model_call=True)['status'],'NATIVE_AGENT_RESPONDED')
        self.assertEqual(status.call_count,2)
        self.assertEqual(status.call_args.kwargs['env'],model.call_args.kwargs['env'])
