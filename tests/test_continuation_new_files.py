import io
import json
import os
from pathlib import Path
import sys
import tomllib
import types
import unittest
from unittest.mock import patch
import test_native_continuation as fixture
from workledger.continuation_clients import approved_new_files, build
from workledger.native_continuation import prepare,run


class NewFileTests(unittest.TestCase):
    setUp=fixture.NativeContinuationTests.setUp
    export=fixture.NativeContinuationTests.export

    def test_paths_are_literal_new_source_paths_only(self):
        self.assertEqual(approved_new_files(self.project,['src/new.py']),['src/new.py'])
        for name in ('../outside.py','/outside.py','a//b.py','./new.py','*.py','a?.py',
                     '.git/config','.claude/settings.json','AGENTS.md','nested/GEMINI.md',
                     'OWL_CONTINUATION.json','sub/OWL_X.json','SOUL.md','credentials.json',
                     'README.md','C:/file.py','config.env','settings.json','mcp.json','opencode.jsonc'):
            with self.subTest(name=name),self.assertRaises(ValueError):
                approved_new_files(self.project,[name])
        (self.project/'link').symlink_to(self.root,target_is_directory=True)
        with self.assertRaises(ValueError):approved_new_files(self.project,['link/escape.py'])
        with self.assertRaises(ValueError):approved_new_files(self.project,['a.py','a.py'])
        with self.assertRaises(ValueError):approved_new_files(self.project,['a.py','a.py/b.py'])
        with self.assertRaises(ValueError):approved_new_files(self.project,[f'{i}.py' for i in range(33)])

    def test_both_native_policies_grant_only_requested_paths(self):
        for target in ('gemini','opencode'):
            evidence=self.root/target;evidence.mkdir()
            with patch('workledger.continuation_clients.native_key',side_effect=lambda c,e:c):
                cmd,env=build(target,self.project,evidence,'Create',True,create_files=['src/new.py'])
            self.assertFalse((self.project/'src/new.py').exists())
            if target=='opencode':
                permissions=json.loads(env['OPENCODE_CONFIG_CONTENT'])['permission']
                self.assertEqual(permissions['edit']['src/new.py'],'allow')
                self.assertNotIn('src/other.py',permissions['edit'])
            else:
                rules=tomllib.loads((evidence/'policy.toml').read_text())['rule']
                self.assertIn('src/new',rules[-1]['argsPattern'])

    def test_product_cli_creation_and_receipt_and_unapproved_output_failure(self):
        self.export()
        for unauthorized in (False,True):
            dest=self.root/str(unauthorized)
            prepare(self.archive,'gemini',dest,'Create helper',acknowledge_private_history=True)
            def invoke(cmd,env,workspace,stdout,stderr,timeout):
                path=workspace/('unapproved.py' if unauthorized else 'helper.py')
                path.write_text('def answer(): return 42\n')
                stdout.write(b'{"type":"message","role":"assistant","content":"done"}\n{"type":"result","status":"success"}\n')
                return 0
            with patch('workledger.native_continuation.shutil.which',return_value='/fake/gemini'), \
                 patch('workledger.continuation_clients.build',return_value=(['fake'],{})), \
                 patch('workledger.continuation_clients.invoke',side_effect=invoke):
                result=run(self.archive,dest,approve_model_call=True,approve_workspace_write=True,create_files=['helper.py'])
            self.assertEqual(result['status'],'CONTINUATION_UNAPPROVED_FILES_CREATED' if unauthorized else 'NATIVE_AGENT_RESPONDED')
            self.assertEqual(result['approved_new_files'],['helper.py'])
            with self.assertRaises(FileExistsError):
                run(self.archive,dest,approve_model_call=True,approve_workspace_write=True,create_files=['helper.py'])
        self.assertFalse((self.project/'helper.py').exists())

    def test_creation_without_write_consent_starts_nothing(self):
        self.export()
        prepare(self.archive,'opencode',self.out,'Create',acknowledge_private_history=True)
        with self.assertRaisesRegex(ValueError,'write approval'):
            run(self.archive,self.out,approve_model_call=True,create_files=['helper.py'])
        self.assertFalse((self.out/'evidence').exists())

    def test_hermes_can_create_only_explicit_missing_file(self):
        from workledger.continuation_hermes import install
        policy=self.root/'policy.json'
        policy.write_text(json.dumps({'workspace':str(self.project),'read':['new.py'],'write':['new.py']}))
        module=types.ModuleType('model_tools');calls=[]
        module.handle_function_call=lambda n,a,*x,**kw:calls.append((n,a)) or '{}'
        module.get_tool_definitions=lambda *a,**kw:[]
        with patch.dict(sys.modules,{'model_tools':module}),patch.dict(os.environ,{
            'OWL_NATIVE_POLICY':str(policy),'OWL_NATIVE_EVENTS':str(self.root/'events'), 'GEMINI_API_KEY':'synthetic'}):
            install()
            self.assertIn('denied',module.handle_function_call('read_file',{'path':'new.py'}))
            module.handle_function_call('write_file',{'path':'new.py','content':'pass'})
            self.assertIn('denied',module.handle_function_call('write_file',{'path':'other.py','content':'pass'}))
        self.assertEqual(len(calls),1)

    def test_main_flag_and_wizard_forward_creation_paths(self):
        from workledger.public_cli import main
        from workledger.quickstart import continue_prompt
        self.export()
        with patch('workledger.native_continuation.run',return_value={'status':'NATIVE_AGENT_RESPONDED'}) as execute:
            with __import__('contextlib').redirect_stdout(io.StringIO()):
                self.assertEqual(main(['continue','start',str(self.archive),'--to','gemini','--destination',str(self.out),
                    '--goal','Create','--acknowledge-private-history','--approve-model-call','--approve-workspace-write',
                    '--create-file','src/new.py']),0)
            self.assertEqual(execute.call_args.kwargs['create_files'],['src/new.py'])
        replies=iter([str(self.archive),'4','Create','YES','YES','YES','YES','src/other.py'])
        with patch('workledger.quickstart._output_parent',return_value=self.root/'wizard'), \
             patch('workledger.native_continuation.run',return_value={'status':'NATIVE_AGENT_RESPONDED'}) as execute:
            continue_prompt(lambda prompt:next(replies),io.StringIO())
        self.assertEqual(execute.call_args.kwargs['create_files'],['src/other.py'])

    def test_gemini_uses_short_rules_for_large_project_inventories(self):
        import re
        for i in range(80):
            (self.project / ('module_' + str(i) + '.py')).write_text('pass')
        evidence=self.root/'large-policy';evidence.mkdir()
        with patch('workledger.continuation_clients.native_key',side_effect=lambda c,e:c):
            build('gemini',self.project,evidence,'Create',True,create_files=['src/new.py'])
        rules=tomllib.loads((evidence/'policy.toml').read_text())['rule'][1:]
        self.assertGreater(len(rules),80)
        self.assertTrue(all(len(r['argsPattern'])<1000 for r in rules))
        # Same conservative structural guard used by Gemini 0.67.0.
        self.assertFalse(any(re.search(r'\([^)]*[*+?{].*\)[*+?{]', r['argsPattern']) for r in rules))
        reads=[re.compile(r['argsPattern']) for r in rules if r['toolName']==['read_file']]
        for value in ('README.md','./README.md',str(self.project.resolve()/'README.md')):
            self.assertTrue(any(p.search(json.dumps({'file_path':value})) for p in reads))
        self.assertFalse(any(p.search(json.dumps({'file_path':'../outside.py'})) for p in reads))
