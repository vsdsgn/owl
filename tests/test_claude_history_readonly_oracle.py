"""Checker failure guards are offline fixtures, not real-client acceptance."""
import copy
import json
import unittest
from qa.rc_review.claude_history_readonly_oracle import verify


class ReadonlyHistoryOracleTests(unittest.TestCase):
    def fixture(self):
        answer='historical owner answer'
        context={'history':[{'portable_session_id':'s','messages':[{'role':'user','content':json.dumps([{'answer':answer}])}]}]}
        events=[{'type':'system','subtype':'init','apiKeySource':'none','tools':['Read','Glob','Grep']}]
        for ident,name,text in [('i','OWL_HANDOFF_INDEX.json','index'),('h','OWL_HANDOFF_HISTORY.md','1\t### Message 1: user\n2\t'+json.dumps(answer))]:
            events += [{'message':{'content':[{'type':'tool_use','id':ident,'name':'Read','input':{'file_path':'/copy/'+name}}]}},
                       {'message':{'content':[{'type':'tool_result','tool_use_id':ident,'content':text}]}}]
        events += [{'type':'result','subtype':'success','is_error':False,'num_turns':3,'result':json.dumps({'answers':[{'topic':'x','session':'s','message':1,'quote':answer}]})}]
        return events,context,'/copy',{'x':('s',1)},'question without answer',{'file':'sha'},{'file':'sha'}

    def test_complete_read_trace_and_exact_reference_are_required(self):
        self.assertEqual(verify(*self.fixture())['exact_source_citations'],1)

    def test_missing_tool_result_cannot_be_replaced_with_correct_final_answer(self):
        args=list(self.fixture());args[0].pop(4)
        with self.assertRaises(AssertionError):verify(*args)

    def test_changed_files_answer_leak_write_tool_and_wrong_citation_are_rejected(self):
        for kind in ('changed','leak','tools','citation','read'):
            args=copy.deepcopy(list(self.fixture()))
            if kind=='changed':args[-1]={'file':'changed'}
            if kind=='leak':args[4]='historical owner answer'
            if kind=='tools':args[0][0]['tools'].append('Write')
            if kind=='citation':args[3]={'x':('s',2)}
            if kind=='read':args[0][4]['message']['content'][0]['content']='1\tNo answer here'
            with self.subTest(kind=kind),self.assertRaises(AssertionError):verify(*args)
