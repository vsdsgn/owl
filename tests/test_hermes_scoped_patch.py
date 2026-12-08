"""Hermes literal edits retain the existing path and read/write boundaries."""
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from workledger.continuation_hermes import install


class HermesScopedPatchTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory(prefix='owl-hermes-patch-')
        self.addCleanup(temporary.cleanup);self.root=Path(temporary.name).resolve()
        (self.root/'source.py').write_text('value = 1\n')
        (self.root/'OWL_HANDOFF_CONTEXT.json').write_text('{}')
        self.policy=self.root/'policy.json'
        self.calls=[];self.module=types.ModuleType('model_tools')
        def original(name,args,*a,**kw):
            self.calls.append((name,args))
            if name=='patch':
                target=Path(args['path']);text=target.read_text()
                if text.count(args['old_string'])!=1:return json.dumps({'error':'not unique'})
                target.write_text(text.replace(args['old_string'],args['new_string'],1))
            return json.dumps({'success':True})
        self.module.handle_function_call=original
        self.module.get_tool_definitions=lambda *a,**kw:[{'type':'function','function':{'name':n,'parameters':{'patch':'unsafe upstream variant'}}}
            for n in ('read_file','write_file','patch','terminal','search_files')]

    def gate(self,writable):
        self.policy.write_text(json.dumps({'workspace':str(self.root),
            'read':['source.py','OWL_HANDOFF_CONTEXT.json'],'write':writable}))
        modules=patch.dict(sys.modules,{'model_tools':self.module});modules.start();self.addCleanup(modules.stop)
        environment=patch.dict(os.environ,{'OWL_NATIVE_POLICY':str(self.policy),'GEMINI_API_KEY':'synthetic-only',
                                           'OWL_NATIVE_EVENTS':str(self.root/'events.jsonl')})
        environment.start();self.addCleanup(environment.stop)
        install()

    def test_literal_patch_uses_authorized_path_and_preserves_other_file_bytes(self):
        self.gate(['source.py']);metadata=(self.root/'OWL_HANDOFF_CONTEXT.json').read_bytes()
        reply=self.module.handle_function_call('patch',{'path':'source.py','old_string':'1','new_string':'2'})
        self.assertTrue(json.loads(reply)['success'])
        self.assertEqual((self.root/'source.py').read_text(),'value = 2\n')
        self.assertEqual((self.root/'OWL_HANDOFF_CONTEXT.json').read_bytes(),metadata)
        self.assertEqual(self.calls[0][1]['path'],str(self.root/'source.py'))
        self.assertEqual(json.loads((self.root/'events.jsonl').read_text()),{'tool':'patch','path':'source.py'})

    def test_readonly_metadata_and_outside_paths_never_reach_native_dispatch(self):
        self.gate([])
        for name in ('source.py','OWL_HANDOFF_CONTEXT.json','../outside.py'):
            response=self.module.handle_function_call('patch',{'path':name,'old_string':'x','new_string':'y'})
            self.assertIn('error',json.loads(response))
        self.assertEqual(self.calls,[]);self.assertFalse((self.root/'events.jsonl').exists())

    def test_multifile_payload_replace_all_and_oversized_edits_are_denied(self):
        self.gate(['source.py']);base={'path':'source.py','old_string':'1','new_string':'2'}
        for extra in ({'mode':'patch','patch':'*** Update File: /outside'}, {'patch':'hidden payload'},
                      {'mode':'patch'}, {'replace_all':True}, {'replace_all':1},
                      {'old_string':''}, {'new_string':'x'*100001}, {'unknown_path':'/outside'}):
            self.assertIn('error',json.loads(self.module.handle_function_call('patch',{**base,**extra})))
        self.assertEqual(self.calls,[]);self.assertEqual((self.root/'source.py').read_text(),'value = 1\n')

    def test_schema_exposes_only_literal_single_file_parameters(self):
        self.gate(['source.py']);tools=self.module.get_tool_definitions()
        self.assertEqual({t['function']['name'] for t in tools},{'read_file','write_file','patch'})
        schema=next(t['function']['parameters'] for t in tools if t['function']['name']=='patch')
        self.assertEqual(set(schema['properties']),{'path','old_string','new_string'})
        self.assertFalse(schema['additionalProperties'])
        self.assertEqual(set(schema['required']),set(schema['properties']))
