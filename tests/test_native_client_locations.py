"""Explicit runtime/auth locations must not weaken isolated source/profile selection."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from workledger.continuation_clients import build, native_key
from workledger.native_session_auto import _stores
from qa_clean_migrate_continue import steps


class NativeLocationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='owl-native-locations-')
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        self.workspace=self.root/'workspace';self.workspace.mkdir()
        (self.workspace/'file.py').write_text('pass')

    def test_personal_auth_home_is_used_only_by_loader(self):
        isolated=self.root/'isolated';isolated.mkdir()
        personal=self.root/'personal';personal.mkdir()
        bundle=self.root/'bundle';bundle.mkdir()
        (bundle/'gemini').touch()
        (bundle/'core-test.js').write_text('export const loadApiKey = async () => null;')
        evidence=self.root/'evidence';evidence.mkdir()
        with patch.dict(os.environ,{'HOME':str(isolated),'OWL_GEMINI_AUTH_HOME':str(personal)}), \
             patch('workledger.continuation_clients.shutil.which',return_value=str(bundle/'gemini')):
            with patch.dict(os.environ,{'GEMINI_API_KEY':''}):
                cmd,env=build('gemini',self.workspace,evidence,'Continue',False)
            stores=_stores()
        self.assertEqual(cmd[3],str(personal))
        self.assertEqual(stores['codex'],isolated/'.codex/sessions')
        self.assertNotEqual(env['HOME'],str(personal))
        self.assertNotIn('OWL_GEMINI_AUTH_HOME',env)
        self.assertNotIn('GOOGLE_CLOUD_PROJECT',env)
        for p in evidence.rglob('*'):
            if p.is_file():self.assertNotIn(str(personal),p.read_text())

    def test_explicit_hermes_runtime_uses_new_profile_not_runtime_state(self):
        runtime=self.root/'custom-runtime';(runtime/'venv/bin').mkdir(parents=True)
        (runtime/'venv/bin/python').touch();(runtime/'hermes').touch()
        evidence=self.root/'evidence';evidence.mkdir()
        with patch.dict(os.environ,{'OWL_HERMES_RUNTIME':str(runtime)}), \
             patch('workledger.continuation_clients.native_key',side_effect=lambda c,e:c):
            cmd,env=build('hermes',self.workspace,evidence,'Continue',False)
        self.assertEqual(cmd[0],str(runtime/'venv/bin/python'))
        self.assertEqual(cmd[1],str(runtime/'hermes'))
        self.assertTrue(Path(env['HERMES_HOME']).is_relative_to(evidence))
        self.assertNotIn('OWL_HERMES_RUNTIME',env)
        self.assertFalse((runtime/'state.db').exists())

    def test_missing_runtime_is_a_setup_error_not_an_ambient_fallback(self):
        evidence=self.root/'evidence';evidence.mkdir()
        with patch.dict(os.environ,{'OWL_HERMES_RUNTIME':str(self.root/'absent')}):
            with self.assertRaisesRegex(ValueError,'OWL_HERMES_RUNTIME'):
                build('hermes',self.workspace,evidence,'Continue',False)

    def test_terminal_plans_select_each_requested_recipient(self):
        for agent,recipients,selection in [('gemini','3,4','1'),('hermes','3,5','2'),('opencode','3,4','2')]:
            plan=dict(steps(self.root,agent=agent))
            self.assertEqual(plan['Recipient numbers'],recipients)
            self.assertEqual(plan['Continue in:'],selection)
