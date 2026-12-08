"""Offline cost/attempt guards; no real keys or provider calls."""
import json
from pathlib import Path
import tempfile
import unittest
from qa.rc_review.openrouter_budget import Budget, capped_key


class QABudgetTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup)
        self.root=Path(t.name)/'budget';self.budget=Budget(self.root)
        self.body={'model':'anthropic/claude-haiku-5.5','stream':False,'max_tokens':4096,
                   'tool_choice':'none','provider':{'allow_fallbacks':False,'require_parameters':True,'data_collection':'deny'}}
        self.cap={'data':{'limit':5,'limit_remaining':5,'limit_reset':None,
                         'is_management_key':False,'is_provisioning_key':False,'include_byok_in_limit':True}}
        self.posts=0
    def transport(self,method,url,key,body=None):
        if method=='GET':return self.cap
        self.posts+=1
        self.assertEqual(json.loads(self.budget.path.read_text())['posts'][-1]['state'],'OUTCOME_UNKNOWN')
        return {'usage':{'cost':0.1,'prompt_tokens':100,'completion_tokens':50}}
    def test_three_post_limit_survives_reopen_and_reservation_precedes_send(self):
        for i in range(3):
            body=dict(self.body,messages=[{'role':'user','content':f'candidate-{i}'}])
            Budget(self.root).post('sk-or-synthetic',body,self.transport)
        with self.assertRaises(ValueError):self.budget.post('sk-or-synthetic',self.body,self.transport)
        self.assertEqual(self.posts,3)
    def test_same_accounted_request_is_not_dispatched_again(self):
        self.budget.post('sk-or-synthetic',self.body,self.transport)
        with self.assertRaisesRegex(ValueError,'already attempted'):
            Budget(self.root).post('sk-or-synthetic',self.body,self.transport)
        self.assertEqual(self.posts,1)
    def test_unknown_network_outcome_blocks_another_attempt(self):
        def fail(method,*args):
            if method=='GET':return self.cap
            raise TimeoutError('simulated')
        with self.assertRaises(TimeoutError):self.budget.post('sk-or-synthetic',self.body,fail)
        with self.assertRaisesRegex(ValueError,'unknown prior outcome'):
            self.budget.post('sk-or-synthetic',self.body,self.transport)
        self.assertEqual(self.posts,0)
    def test_missing_cost_retains_unknown_and_cannot_be_retried(self):
        with self.assertRaises(ValueError):self.budget.post('sk-or-synthetic',self.body,lambda method,*a:self.cap if method=='GET' else {})
        with self.assertRaises(ValueError):self.budget.post('sk-or-synthetic',self.body,self.transport)
    def test_uncapped_resetting_and_privileged_keys_fail_before_post(self):
        for key,value in [('limit',None),('limit',6),('limit_reset','monthly'),('is_management_key',True),('include_byok_in_limit',False)]:
            cap={'data':dict(self.cap['data'],**{key:value})}
            with self.subTest(key=key,value=value),self.assertRaises(ValueError):capped_key(cap)
        self.cap['data']['limit']=50
        with self.assertRaises(ValueError):self.budget.post('sk-or-synthetic',self.body,self.transport)
        self.assertEqual(self.posts,0)
    def test_malformed_accounting_and_over_budget_are_rejected(self):
        self.budget.path.write_text(json.dumps({'schema':'owl-openrouter-5usd-3posts-1','posts':[{'state':'ACCOUNTED','cost_usd':5}]}))
        with self.assertRaisesRegex(ValueError,'dollar budget'):self.budget.post('sk-or-synthetic',self.body,self.transport)
        self.assertEqual(self.posts,0)

    def test_explicit_existing_key_needs_bounded_priced_text(self):
        self.cap['data'].update(limit=25,limit_reset='monthly',include_byok_in_limit=False)
        body=dict(self.body,messages=[{'role':'user','content':'real selected task'}])
        with self.assertRaises(ValueError):self.budget.post('sk-or-synthetic',body,self.transport,allow_existing_key=True)
        body['provider']=dict(body['provider'],max_price={'prompt':1,'completion':2,'request':0})
        def cheap(method,*args):
            if method=='GET':return self.cap
            self.posts+=1
            return {'usage':{'cost':.001,'prompt_tokens':100,'completion_tokens':50}}
        self.budget.post('sk-or-synthetic',body,cheap,allow_existing_key=True)
        self.assertEqual(self.posts,1)
        self.assertEqual(json.loads(self.budget.path.read_text())['posts'][0]['preflight']['reserved_usd'],.05)
    def test_existing_key_large_prompt_or_excess_cost_stops(self):
        body=dict(self.body,messages=[{'role':'user','content':'x'*20000}])
        body['provider']=dict(body['provider'],max_price={'prompt':1,'completion':2,'request':0})
        with self.assertRaises(ValueError):self.budget.post('sk-or-synthetic',body,self.transport,allow_existing_key=True)
        body['messages'][0]['content']='bounded task'
        with self.assertRaises(ValueError):self.budget.post('sk-or-synthetic',body,self.transport,allow_existing_key=True)
        self.assertEqual(json.loads(self.budget.path.read_text())['posts'][0]['state'],'OUTCOME_UNKNOWN')
