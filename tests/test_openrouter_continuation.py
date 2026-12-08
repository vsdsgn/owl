"""Offline real CLI/wizard flow and refusal gates; no live provider calls."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from workledger import openrouter_continuation as api
from workledger.native_continuation import prepare as native_prepare
from workledger.unified_transfer import export_transfer
from workledger.portable import canonical

FUNCTION='def count(items):\n    return len(items)\n'
TESTS='import unittest\nclass CountTests(unittest.TestCase):\n    def test_count(self):\n        self.assertEqual(2, 2)\n'


class OpenRouterContinuationTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve();self.project=self.root/'project';self.project.mkdir()
        (self.project/'task.py').write_text('def count(items):\n    return 0\n')
        (self.project/'tests').mkdir();(self.project/'tests/test_old.py').write_text('# retained\n')
        self.store=self.root/'store';self.store.mkdir()
        (self.store/'history.jsonl').write_text(json.dumps({'type':'session_meta','payload':{'cwd':str(self.project)}})+'\n'+
            json.dumps({'type':'response_item','payload':{'type':'message','role':'user','content':[{'type':'input_text','text':'Count every item; keep zero for empty input.'}]}})+'\n')
        self.case=self.root/'case';self.case.mkdir();self.archive=self.case/'source.owltransfer';self.dest=self.case/'run'
        with patch('workledger.native_session_auto._stores',return_value={'codex':self.store,'claude':self.root/'absent'}):
            export_transfer(self.project,self.archive,'Fix task.py count',acknowledge_private_history=True)
        native_prepare(self.archive,'claude',self.dest,'Fix task.py count',acknowledge_private_history=True)
        self.workspace=self.dest/'workspace';self.proposal=self.dest/'proposal'
        self.key=self.root/'key';self.key.write_text('sk-or-synthetic-private-test-key');self.key.chmod(0o600)
        self.budget=self.root/'budget';self.calls=[]
        self.reply={'model':api.MODEL,'choices':[{'finish_reason':'stop','message':{'role':'assistant','content':json.dumps({'function':FUNCTION,'tests':TESTS})}}],
                    'usage':{'cost':.001,'prompt_tokens':100,'completion_tokens':100}}
    def prepare(self):
        return api.prepare(self.dest,self.proposal,file='task.py',function='count',test_file='tests/test_new.py',goal='Count all items')
    def transport(self,method,url,key,body=None):
        self.calls.append(method)
        if method=='GET':return {'data':{'limit_remaining':20,'is_management_key':False,'is_provisioning_key':False}}
        self.assertTrue((self.proposal/'attempt.json').is_file())
        self.assertEqual(body['provider']['max_price'],{'prompt':1,'completion':2,'request':0})
        return self.reply
    def run_api(self):
        return api.run(self.proposal,key_file=self.key,budget_directory=self.budget,approve_model_call=True,
                       acknowledge_history_disclosure=True,transport=self.transport)
    def test_preview_no_network_then_review_and_explicit_apply_only(self):
        result=self.prepare();self.assertEqual(result['selected_messages'],1);self.assertEqual(self.calls,[])
        before=(self.workspace/'task.py').read_bytes()
        result=self.run_api();self.assertEqual(result['files_written_to_workspace'],0)
        self.assertEqual((self.workspace/'task.py').read_bytes(),before)
        review=api.review(self.proposal);self.assertIn('return len(items)',review['diff'])
        with self.assertRaises(ValueError):api.apply(self.proposal,approve_reviewed_patch=True,review_sha256='wrong')
        with self.assertRaises(ValueError):api.apply(self.proposal,review_sha256=review['review_sha256'])
        result=api.apply(self.proposal,approve_reviewed_patch=True,review_sha256=review['review_sha256'])
        self.assertFalse(result['tests_executed']);self.assertEqual((self.workspace/'task.py').read_text(),FUNCTION)
        self.assertEqual((self.project/'task.py').read_text(),'def count(items):\n    return 0\n')
    def test_missing_consents_never_read_key_or_call_provider(self):
        self.prepare()
        with self.assertRaises(ValueError):api.run(self.proposal,key_file='absent',budget_directory=self.budget,transport=self.transport)
        with self.assertRaises(ValueError):api.run(self.proposal,key_file='absent',budget_directory=self.budget,approve_model_call=True,transport=self.transport)
        self.assertEqual(self.calls,[])
    def test_edited_workspace_or_plan_rejected_before_dispatch(self):
        self.prepare();(self.workspace/'task.py').write_text('changed')
        with self.assertRaises(ValueError):self.run_api()
        self.assertEqual(self.calls,[])
    def test_changed_plan_rejected(self):
        self.prepare();p=self.proposal/'plan.json';d=json.loads(p.read_text());d['spec']['file']='other.py';p.write_text(json.dumps(d))
        with self.assertRaises(ValueError):self.run_api()
        self.assertEqual(self.calls,[])
    def test_timeout_persists_attempt_and_cannot_repeat(self):
        self.prepare()
        def fail(method,*args):
            if method=='GET':return {'data':{'limit_remaining':20,'is_management_key':False,'is_provisioning_key':False}}
            raise TimeoutError('synthetic')
        with self.assertRaises(TimeoutError):api.run(self.proposal,key_file=self.key,budget_directory=self.budget,approve_model_call=True,acknowledge_history_disclosure=True,transport=fail)
        with self.assertRaises(FileExistsError):self.run_api()
        self.assertEqual(self.calls,[])
    def test_unsafe_scope_rejected_offline(self):
        for source,target in [('../task.py','tests/test_new.py'),('task.py','tests/test_old.py'),('task.py','OWL_NEW.py'),('task.py','tests/test_missing/new.py')]:
            with self.subTest(source=source,target=target),self.assertRaises(ValueError):
                api.prepare(self.dest,self.proposal,file=source,function='count',test_file=target,goal='Count')
        self.assertFalse(self.proposal.exists())
    def test_response_mutation_requires_fresh_review_hash(self):
        self.prepare();self.run_api();review=api.review(self.proposal)
        self.reply['choices'][0]['message']['content']=json.dumps({'function':'def count(items):\n    return 99\n','tests':TESTS})
        (self.proposal/'response.json').write_bytes(canonical(self.reply))
        with self.assertRaises(ValueError):api.apply(self.proposal,approve_reviewed_patch=True,review_sha256=review['review_sha256'])
        self.assertFalse((self.workspace/'tests/test_new.py').exists())
    def test_signature_and_generated_syntax_refused_without_workspace_writes(self):
        self.prepare();before=(self.workspace/'task.py').read_bytes()
        self.reply['choices'][0]['message']['content']=json.dumps({'function':'def different(x):\n    return x','tests':TESTS})
        with self.assertRaises(ValueError):self.run_api()
        self.assertEqual((self.workspace/'task.py').read_bytes(),before)
    def test_apply_failure_rolls_back_only_new_test(self):
        self.prepare();self.run_api();review=api.review(self.proposal);before=(self.workspace/'task.py').read_bytes()
        with patch('workledger.openrouter_continuation.os.replace',side_effect=OSError('synthetic disk error')):
            with self.assertRaises(OSError):api.apply(self.proposal,approve_reviewed_patch=True,review_sha256=review['review_sha256'])
        self.assertEqual((self.workspace/'task.py').read_bytes(),before)
        self.assertFalse((self.workspace/'tests/test_new.py').exists())
    def test_public_cli_prepare_and_review(self):
        p=subprocess.run([sys.executable,'-B','-m','workledger.public_cli','continue','openrouter','prepare',str(self.dest),
                          '--output',str(self.proposal),'--file','task.py','--function','count','--test-file','tests/test_new.py','--goal','Count all items'],capture_output=True,text=True)
        self.assertEqual(p.returncode,0,p.stderr);self.assertEqual(json.loads(p.stdout)['model_calls'],0)
        self.run_api()
        p=subprocess.run([sys.executable,'-B','-m','workledger.public_cli','continue','openrouter','review',str(self.proposal)],capture_output=True,text=True)
        self.assertEqual(p.returncode,0,p.stderr);self.assertIn('Review SHA-256:',p.stdout)
    def test_wizard_decline_api_leaves_prepared_task_unchanged(self):
        from workledger.quickstart import wizard
        answers=iter(['10',str(self.dest),'1','','task.py','count','tests/test_new.py','Count items','no'])
        result=wizard(lambda prompt:next(answers),out=io.StringIO())
        self.assertEqual(result['model_calls'],0);self.assertFalse((self.dest/'openrouter-proposal/attempt.json').exists())
    def test_wizard_api_consent_does_not_grant_apply_consent(self):
        from workledger.quickstart import wizard
        real=api.run
        def injected(*args,**kwargs):return real(*args,**kwargs,transport=self.transport)
        self.proposal=self.dest/'openrouter-proposal'
        answers=iter(['10',str(self.dest),'1','','task.py','count','tests/test_new.py','Count items','YES',str(self.key),str(self.budget),'no'])
        with patch('workledger.openrouter_continuation.run',side_effect=injected):
            result=wizard(lambda prompt:next(answers),out=io.StringIO())
        self.assertEqual(result['status'],'OPENROUTER_PATCH_AWAITING_REVIEW')
        self.assertFalse((self.workspace/'tests/test_new.py').exists())
    def test_syntax_error_and_tool_reply_leave_workspace_untouched(self):
        self.prepare()
        self.reply['choices'][0]['message']['content']=json.dumps({'function':'def count(:','tests':TESTS})
        with self.assertRaises(ValueError):self.run_api()
        self.assertEqual((self.workspace/'task.py').read_text(),'def count(items):\n    return 0\n')
    def test_secret_pattern_and_oversized_context_refused_before_network(self):
        with self.assertRaises(ValueError):
            api.prepare(self.dest,self.proposal,file='task.py',function='count',test_file='tests/test_new.py',
                        goal='Do not send '+('sk-'+'x'*32))
        self.assertFalse(self.proposal.exists())
        context=self.workspace/'OWL_HANDOFF_CONTEXT.json'
        obj=json.loads(context.read_text());obj['history'][0]['messages'][0]['content']='x'*20000
        context.write_text(json.dumps(obj))
        with self.assertRaisesRegex(ValueError,'16 KiB'):
            api._spec({'destination':str(self.dest)},'task.py','count','tests/test_new.py','Count',None,None)
    def test_cli_apply_enforces_review_hash(self):
        self.prepare();self.run_api();result=api.review(self.proposal)
        p=subprocess.run([sys.executable,'-B','-m','workledger.public_cli','continue','openrouter','apply',str(self.proposal),
                          '--approve-reviewed-patch','--review-sha256',result['review_sha256']],capture_output=True,text=True)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(json.loads(p.stdout)['status'],'OPENROUTER_REVIEWED_PATCH_APPLIED')
    def test_budget_or_key_cannot_be_written_inside_workspace(self):
        self.prepare()
        with self.assertRaises(ValueError):api.run(self.proposal,key_file=self.key,budget_directory=self.workspace/'budget',approve_model_call=True,acknowledge_history_disclosure=True,transport=self.transport)
        self.assertEqual(self.calls,[])
    def test_pasted_key_is_never_echoed_as_a_missing_filename(self):
        secret='sk-or-'+('synthetic'*4)
        with self.assertRaises(ValueError) as caught:
            api.run(self.proposal,key_file=secret,budget_directory=self.budget,approve_model_call=True,
                    acknowledge_history_disclosure=True,transport=self.transport)
        self.assertNotIn(secret,str(caught.exception));self.assertIn('FILE path',str(caught.exception))
        self.assertEqual(self.calls,[])
    def test_wizard_reopens_existing_reply_for_review_without_second_call(self):
        from workledger.quickstart import wizard
        self.proposal=self.dest/'openrouter-proposal';self.prepare();self.run_api()
        before=list(self.calls)
        answers=iter(['10',str(self.dest),'YES'])
        result=wizard(lambda prompt:next(answers),out=io.StringIO())
        self.assertEqual(result['status'],'OPENROUTER_REVIEWED_PATCH_APPLIED')
        self.assertEqual(self.calls,before)
    def test_status_and_cli_inspection_are_offline_and_unknown_attempt_cannot_replay(self):
        self.prepare();self.assertEqual(api.status(self.proposal)['status'],'OPENROUTER_PREPARED_NO_CALL')
        (self.proposal/'attempt.json').write_text('{}')
        self.assertEqual(api.status(self.proposal)['status'],'OPENROUTER_ATTEMPTED_NO_REPLAY')
        self.assertEqual(self.calls,[])
