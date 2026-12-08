"""Real-repository regressions: explicit execution mode and bounded event evidence."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from workledger.continuation_clients import build, FILE_AGENT_MAX_TURNS, GEMINI_MAX_TURNS
from workledger.native_continuation import _cli_args, prepare, run, MAX_LOG, MAX_RESPONSE
from workledger.unified_transfer import export_transfer


class RealProjectClientLimitsTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix='owl-real-client-limits-')
        self.addCleanup(temp.cleanup);self.root=Path(temp.name)
        self.project=self.root/'project';self.project.mkdir()
        (self.project/'code.py').write_text('pass\n')
        self.archive=self.root/'source.owltransfer';self.destination=self.root/'run'
        with patch('workledger.native_session_auto._stores',return_value={
                'codex':self.root/'empty1','claude':self.root/'empty2'}):
            export_transfer(self.project,self.archive,'Continue',acknowledge_private_history=True)

    def test_prompt_states_actual_approval_and_file_tool_limits(self):
        for target in ('gemini','opencode','hermes'):
            for write in (False,True):
                prompt=_cli_args(target,self.project,'Implement agreed fix',self.root,allow_write=write)[-1]
                active='Current mode: WORKSPACE WRITE.' if write else 'Current mode: READ ONLY.'
                inactive='Current mode: READ ONLY.' if write else 'Current mode: WORKSPACE WRITE.'
                self.assertIn(active,prompt);self.assertNotIn(inactive,prompt)
                self.assertIn('no terminal, search, directory listing or test execution',prompt)
                self.assertIn('not historical snippets',prompt)
                self.assertIn('do not reread duplicate history',prompt)

    def _events(self,text='Done',noise=300*1024):
        return ('\n'.join(json.dumps(row) for row in [
            {'type':'tool_use','part':{'state':{'status':'error','error':'rule detail '* (noise//12)}}},
            {'type':'text','part':{'text':text}},
            {'type':'step_finish','part':{'reason':'stop'}}])+'\n').encode()

    def _run_opencode(self,payload):
        prepare(self.archive,'opencode',self.destination,'Continue',acknowledge_private_history=True)
        def execute(command,**kwargs):
            kwargs['stdout'].write(payload);return subprocess.CompletedProcess(command,0)
        with patch('workledger.native_continuation.shutil.which',return_value='/fake/opencode'), \
             patch('workledger.native_continuation._run_native',side_effect=execute):
            return run(self.archive,self.destination,approve_model_call=True)

    def test_large_recovered_tool_error_still_produces_truthful_receipt(self):
        payload=self._events()
        self.assertGreater(len(payload),256*1024);self.assertLess(len(payload),MAX_LOG)
        result=self._run_opencode(payload)
        self.assertEqual(result['status'],'NATIVE_AGENT_RESPONDED')
        self.assertEqual(result['changed_files'],0)
        self.assertFalse(result['task_completion_independently_verified'])
        self.assertEqual((self.destination/'evidence/last-message.txt').read_text(),'Done')

    def test_protocol_evidence_remains_bounded(self):
        with self.assertRaisesRegex(ValueError,'evidence exceeded limit'):
            self._run_opencode(b'x'*(MAX_LOG+1))
        self.assertFalse((self.destination/'evidence/receipt.json').exists())

    def test_final_answer_limit_is_not_expanded_with_protocol_logs(self):
        with self.assertRaisesRegex(ValueError,'answer exceeded limit'):
            self._run_opencode(self._events(text='x'*(MAX_RESPONSE+1),noise=0))
        self.assertFalse((self.destination/'evidence/receipt.json').exists())

    def test_gemini_and_hermes_have_bounded_real_project_turn_headroom(self):
        runtime=self.root/'runtime';(runtime/'venv/bin').mkdir(parents=True)
        (runtime/'venv/bin/python').touch();(runtime/'hermes').touch()
        for target in ('gemini','hermes'):
            evidence=self.root/target;evidence.mkdir()
            with patch.dict(os.environ,{'OWL_HERMES_RUNTIME':str(runtime)}), \
                 patch('workledger.continuation_clients.native_key',side_effect=lambda cmd,env:cmd):
                cmd,env=build(target,self.project,evidence,'Continue',True)
            if target=='gemini':
                settings=json.loads((evidence/'gemini/.gemini/settings.json').read_text())
                turns=settings['model']['maxSessionTurns']
            else:
                turns=int(cmd[cmd.index('--max-turns')+1]);self.assertEqual(cmd[cmd.index('--run-budget')+1],'140')
            self.assertEqual(turns,GEMINI_MAX_TURNS if target=='gemini' else FILE_AGENT_MAX_TURNS)
            self.assertGreater(turns,8);self.assertLessEqual(turns,16 if target=='gemini' else 12)
