import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import test_native_continuation as fixture
from workledger.native_continuation import prepare, run, verify_workspace
from workledger.continuation_clients import build, answer


class ExtendedContinuationTests(unittest.TestCase):
    def test_client_policies_handle_literal_special_names_safely(self):
        import tomllib
        workspace=self.root/'special';workspace.mkdir()
        (workspace/("note" + "'" * 3 + "😀.md")).write_text('plain text')
        evidence=self.root/'gemini-policy';evidence.mkdir()
        with patch('workledger.continuation_clients.native_key',side_effect=lambda cmd,env:cmd):
            build('gemini',workspace,evidence,'Continue',True)
        tomllib.loads((evidence/'policy.toml').read_text())
        (workspace/'unsafe*.py').write_text('pass')
        evidence=self.root/'opencode-policy';evidence.mkdir()
        with self.assertRaisesRegex(ValueError,'wildcard'):
            build('opencode',workspace,evidence,'Continue',True)

    setUp = fixture.NativeContinuationTests.setUp
    export = fixture.NativeContinuationTests.export

    def payload(self, target):
        if target == 'gemini':
            return '\n'.join(json.dumps(e) for e in [
                {'type':'message','role':'assistant','content':'OWL-X9'},
                {'type':'result','status':'success'}])
        if target == 'opencode':
            return '\n'.join(json.dumps(e) for e in [
                {'type':'text','part':{'text':'OWL-X9'}},
                {'type':'step_finish','part':{'reason':'stop'}}])
        return 'OWL-X9'

    def test_all_new_clients_use_verified_context_and_receipts(self):
        self.export()
        for target in ('gemini','opencode','hermes'):
            with self.subTest(target=target):
                out=self.root/target
                prepare(self.archive,target,out,'Continue',acknowledge_private_history=True)
                def invoke(command, env, workspace, stdout, stderr, timeout):
                    self.assertIn('OWL-X9',(workspace/'OWL_HANDOFF_CONTEXT.json').read_text())
                    stdout.write(self.payload(target).encode())
                    return 0
                with patch('workledger.native_continuation.shutil.which',return_value='/fake/client'), \
                     patch('workledger.continuation_clients.build',return_value=(['fake'],{})), \
                     patch('workledger.continuation_clients.invoke',side_effect=invoke):
                    result=run(self.archive,out,approve_model_call=True)
                    self.assertEqual(result['status'],'NATIVE_AGENT_RESPONDED')
                    self.assertEqual(result['changed_files'],0)
                    with self.assertRaises(FileExistsError):
                        run(self.archive,out,approve_model_call=True)
                self.assertEqual((out/'evidence/last-message.txt').read_text(),'OWL-X9')
                self.assertEqual(verify_workspace(self.archive,out)['files_changed'],0)

    def test_error_or_incomplete_exit_zero_is_not_success(self):
        self.assertEqual(answer('gemini', '[]'), '')
        self.assertEqual(answer('opencode', '{"type":"text","part":null}'), '')
        self.assertEqual(answer('gemini',json.dumps({'type':'result','status':'error'})), '')
        self.assertEqual(answer('opencode',json.dumps({'type':'text','part':{'text':'error'}})), '')
        self.assertEqual(answer('opencode',json.dumps({'type':'error','error':{}})), '')

    def test_missing_auth_setup_preserves_preparation_for_retry(self):
        self.export()
        prepare(self.archive,'gemini',self.out,'Continue',acknowledge_private_history=True)
        with patch('workledger.native_continuation.shutil.which',return_value='/fake/gemini'), \
             patch('workledger.continuation_clients.build',side_effect=ValueError('Missing personal auth')):
            result=run(self.archive,self.out,approve_model_call=True)
        self.assertEqual(result['status'],'NATIVE_CLIENT_SETUP_REQUIRED')
        self.assertFalse(result['provider_call_attempted'])
        self.assertFalse((self.out/'evidence').exists())
        verify_workspace(self.archive,self.out)

    def test_builder_profiles_deny_writes_until_approved(self):
        workspace=self.root/'workspace';workspace.mkdir()
        (workspace/'code.py').write_text('pass')
        (workspace/'OWL_HANDOFF_CONTEXT.json').write_text('{}')
        for target in ('gemini','opencode'):
            for write in (False,True):
                evidence=self.root/(target+str(write));evidence.mkdir()
                with patch('workledger.continuation_clients.native_key',side_effect=lambda cmd,env:cmd):
                    cmd,env=build(target,workspace,evidence,'Continue',write)
                self.assertNotEqual(env['HOME'],str(Path.home()))
                self.assertNotIn('GOOGLE_CLOUD_PROJECT',env)
                if target=='opencode':
                    rules=json.loads(env['OPENCODE_CONFIG_CONTENT'])['permission']
                    self.assertEqual(rules['edit'].get('code.py'), 'allow' if write else None)
                    self.assertNotIn('OWL_HANDOFF_CONTEXT.json',rules['edit'])
                else:
                    text=(evidence/'policy.toml').read_text()
                    self.assertEqual('replace' in text,write)

    def test_wizard_lists_new_targets_and_runs_selected_client(self):
        from workledger.quickstart import continue_prompt
        self.export()
        for number,target in ((3,'gemini'),(4,'opencode'),(5,'hermes')):
            out=self.root/('wizard'+target)
            replies=iter([str(self.archive),str(number),'Continue','YES','YES','no'])
            with patch('workledger.quickstart._output_parent',return_value=out), \
                 patch('workledger.native_continuation.run',return_value={'status':'TEST_NATIVE_RUN'}) as execute:
                result=continue_prompt(lambda prompt:next(replies),io.StringIO())
            self.assertEqual(result['status'],'TEST_NATIVE_RUN')
            self.assertEqual(execute.call_args.kwargs['approve_workspace_write'],False)
            self.assertTrue((out/'workspace/OWL_HANDOFF_CONTEXT.json').exists())

    def test_migrate_and_continue_uses_backup_and_keeps_migration_on_run_failure(self):
        from workledger.quickstart import continue_migrated
        from workledger.library_migration import migrate, inventory, verify_library
        library=self.root/'library';library.mkdir()
        project=library/'Sample';project.mkdir()
        (project/'README.md').write_text('Synthetic project')
        destination=self.root/'migration';destination.mkdir()
        password='Synthetic migration continuation password 2026'
        migrate(library,destination/'projects',['gemini'],'Continue',password,
                approve_destinations=True,acknowledge_private_history=True,
                acknowledge_multi_recipient_disclosure=True)
        replies=iter(['Continue','YES','no'])
        with patch('workledger.native_continuation.run',side_effect=RuntimeError('native unavailable')):
            with self.assertRaisesRegex(RuntimeError,'native unavailable'):
                continue_migrated(destination,inventory(library),['gemini'],password,
                                  lambda prompt:next(replies),io.StringIO())
        self.assertEqual(verify_library(destination/'projects',password)['project_count'],1)
        self.assertTrue((destination/'continuation/source.owltransfer').is_file())
        self.assertTrue((destination/'continuation/run/workspace/OWL_HANDOFF_CONTEXT.json').is_file())

    def test_public_cli_returns_failure_for_unsuccessful_native_run(self):
        import contextlib
        from workledger.public_cli import main
        self.export()
        output=io.StringIO()
        with patch('workledger.native_continuation.run',return_value={'status':'NATIVE_CLIENT_SETUP_REQUIRED'}), contextlib.redirect_stdout(output):
            code=main(['continue','start',str(self.archive),'--to','gemini','--destination',str(self.out),
                       '--goal','Continue','--acknowledge-private-history','--approve-model-call'])
        self.assertEqual(code,2)
        self.assertEqual(json.loads(output.getvalue())['run']['status'],'NATIVE_CLIENT_SETUP_REQUIRED')

    def test_product_hermes_gate_denies_outside_files_and_metadata_writes(self):
        import types,sys,os
        from workledger.continuation_hermes import install
        workspace=self.root/'guard';workspace.mkdir()
        (workspace/'code.py').write_text('pass')
        (workspace/'OWL_HANDOFF_CONTEXT.json').write_text('{}')
        policy=self.root/'policy.json'
        policy.write_text(json.dumps({'workspace':str(workspace),'read':['code.py','OWL_HANDOFF_CONTEXT.json'],'write':['code.py']}))
        calls=[]
        module=types.ModuleType('model_tools')
        module.handle_function_call=lambda name,args,*a,**kw: calls.append((name,args)) or '{}'
        module.get_tool_definitions=lambda *a,**kw:[{'function':{'name':n}} for n in ('read_file','write_file','terminal')]
        with patch.dict(sys.modules,{'model_tools':module}), patch.dict(os.environ,{
                'GEMINI_API_KEY':'synthetic','OWL_NATIVE_POLICY':str(policy),
                'OWL_NATIVE_EVENTS':str(self.root/'events.jsonl')}):
            install()
            module.handle_function_call('read_file',{'path':'OWL_HANDOFF_CONTEXT.json'})
            module.handle_function_call('write_file',{'path':'code.py','content':'new'})
            for name,path in [('write_file','OWL_HANDOFF_CONTEXT.json'),('read_file','../outside'),('terminal','code.py')]:
                self.assertIn('denied',module.handle_function_call(name,{'path':path}))
        self.assertEqual(len(calls),2)
        self.assertEqual((workspace/'code.py').read_text(),'pass')
