"""Offline guards for native-store → installed Codex/Claude wizard probes."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import tomllib
import unittest
from unittest.mock import patch

from qa_reverse_clients import (TEST_FILE, fresh_handoff_root, handoff_environment,
                                handoff_phase, handoff_steps, main, restrict_source_write)
from workledger.continuation_clients import build


class ReverseClientsTests(unittest.TestCase):
    def test_explicit_hermes_runtime_does_not_resolve_a_missing_account_home(self):
        with tempfile.TemporaryDirectory(prefix='owl-hermes-explicit-runtime-') as name:
            root=Path(name).resolve();workspace=root/'project';workspace.mkdir()
            (workspace/'code.py').write_text('# project\n')
            runtime=root/'runtime';(runtime/'venv/bin').mkdir(parents=True)
            (runtime/'venv/bin/python').touch();(runtime/'hermes').touch()
            evidence=root/'evidence';evidence.mkdir()
            with patch.dict(os.environ,{'OWL_HERMES_RUNTIME':str(runtime)},clear=True), \
                 patch.object(Path,'home',side_effect=RuntimeError('no passwd entry or HOME')), \
                 patch('workledger.continuation_clients.native_key',side_effect=lambda cmd,env:cmd):
                command,env=build('hermes',workspace,evidence,'Continue',False)
            self.assertEqual(command[:2],[str(runtime/'venv/bin/python'),str(runtime/'hermes')])
            self.assertEqual(env['HOME'],str(evidence/'home'))
            self.assertNotIn('GEMINI_API_KEY',env)

    def test_explicit_live_consent_precedes_install_git_and_native_calls(self):
        for source in ('gemini','opencode','hermes'):
            with patch('sys.argv',['qa_reverse_clients.py','--source',source]), \
                 patch('qa_reverse_clients.source_phase') as start, \
                 patch('qa_reverse_clients.handoff_phase') as finish, \
                 contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as stopped:main()
            self.assertEqual(stopped.exception.code,2)
            start.assert_not_called();finish.assert_not_called()

    def test_handoff_requires_an_explicit_preserved_source(self):
        with patch('sys.argv',['qa_reverse_clients.py','--live','--source','hermes','--phase','handoff']), \
             patch('qa_reverse_clients.handoff_phase') as finish, \
             contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as stopped:main()
        self.assertEqual(stopped.exception.code,2);finish.assert_not_called()

    def test_wizard_routes_both_targets_without_repeating_history_only_agreement(self):
        for target,number in (('codex','2'),('claude','1')):
            steps=handoff_steps(Path('/private/source-copies'),'Finish the agreed task',target)
            self.assertEqual(dict(steps)['Recipient numbers'],'1,2')
            self.assertEqual(dict(steps)['Continue in:'],number)
            self.assertEqual(dict(steps)['What should the new agent do?'],'Finish the agreed task')
            self.assertEqual(sum('passphrase' in q.lower() for q,_ in steps),2)
            self.assertFalse(any('New file' in q for q,_ in steps))

    def test_named_attempts_preserve_sources_and_block_repeat_before_model_or_install(self):
        with tempfile.TemporaryDirectory(prefix='owl-reverse-attempt-') as name:
            source=Path(name);original=source/'state.json';original.write_text('unchanged source state')
            first=fresh_handoff_root(source,'claude','first');(first/'result.json').write_text('old evidence')
            with self.assertRaises(FileExistsError):fresh_handoff_root(source,'claude','first')
            second=fresh_handoff_root(source,'codex','first')
            self.assertNotEqual(first,second)
            self.assertEqual((first/'result.json').read_text(),'old evidence')
            self.assertEqual(original.read_text(),'unchanged source state')
            self.assertEqual(first.stat().st_mode & 0o777,0o700)

    def test_unsafe_attempt_names_and_symlinked_parent_are_denied(self):
        with tempfile.TemporaryDirectory(prefix='owl-reverse-attempt-') as name:
            source=Path(name)
            for attempt in ('../escape','', 'a'*41, 'two/parts'):
                with self.assertRaises(ValueError):fresh_handoff_root(source,'claude',attempt)
            outside=source/'other';outside.mkdir();(source/'handoffs').symlink_to(outside)
            with self.assertRaisesRegex(ValueError,'symlinked'):fresh_handoff_root(source,'claude','first')
            self.assertEqual(list(outside.iterdir()),[])

    def test_personal_auth_does_not_change_history_home_or_inherit_api_keys(self):
        args=argparse.Namespace(target='claude',claude_auth_home=Path('/personal'),claude_config_dir=None,
                                codex_home=Path('/codex-auth'))
        state={'discovery_environment':{'HERMES_HOME':'/isolated/source-hermes'}}
        with patch.dict(os.environ,{'ANTHROPIC_API_KEY':'never-forward','CLAUDE_CONFIG_DIR':'/ambient-profile'},clear=True):
            env=handoff_environment(Path('/isolated/recipient'),state,args)
        self.assertEqual(env['HOME'],'/isolated/recipient/home')
        self.assertEqual(env['HERMES_HOME'],'/isolated/source-hermes')
        self.assertEqual(env['OWL_CLAUDE_AUTH_HOME'],'/personal')
        for key in ('ANTHROPIC_API_KEY','CLAUDE_CONFIG_DIR','CODEX_HOME'):self.assertNotIn(key,env)
        args.claude_config_dir=Path('/explicit/profile')
        self.assertEqual(handoff_environment(Path('/isolated/recipient'),state,args)['CLAUDE_CONFIG_DIR'],'/explicit/profile')

    def test_mismatching_source_task_is_rejected_before_new_attempt(self):
        with tempfile.TemporaryDirectory(prefix='owl-reverse-source-') as name:
            root=Path(name);(root/'state.json').write_text(json.dumps({'source':'hermes','revision':'different'}))
            args=argparse.Namespace(evidence_root=root,source='hermes',revision='expected')
            with patch('qa_reverse_clients.fresh_handoff_root') as fresh, \
                 patch('qa_reverse_clients.subprocess.run') as install:
                with self.assertRaisesRegex(AssertionError,'source task/revision'):handoff_phase(args)
            fresh.assert_not_called();install.assert_not_called()

    def test_source_policy_only_writes_the_stub_test_and_keeps_read_denials(self):
        with tempfile.TemporaryDirectory(prefix='owl-reverse-policy-') as name:
            root=Path(name).resolve();workspace=root/'OWL';(workspace/'tests').mkdir(parents=True)
            (workspace/TEST_FILE).write_text('')
            implementation=workspace/'workledger/native_continuation.py'
            implementation.parent.mkdir();implementation.write_text('# source\n')
            runtime=root/'runtime';(runtime/'venv/bin').mkdir(parents=True)
            (runtime/'venv/bin/python').touch();(runtime/'hermes').touch()
            for target in ('gemini','opencode','hermes'):
                evidence=root/target;evidence.mkdir()
                with patch.dict(os.environ,{'OWL_HERMES_RUNTIME':str(runtime)},clear=True), \
                     patch('workledger.continuation_clients.native_key',side_effect=lambda cmd,env:cmd):
                    _,env=build(target,workspace,evidence,'Inspect the real bug',True)
                restrict_source_write(target,evidence,env)
                if target=='gemini':
                    rules=tomllib.loads((evidence/'policy.toml').read_text())['rule']
                    writable=[r for r in rules if r['toolName']==['replace','write_file']]
                    self.assertEqual(len(writable),1)
                    self.assertIn('test_reverse_pending',writable[0]['argsPattern'])
                    self.assertEqual(rules[0]['decision'],'deny')
                    self.assertTrue(any(r['toolName']==['read_file'] and 'native_continuation' in r['argsPattern'] for r in rules))
                elif target=='opencode':
                    permissions=json.loads(env['OPENCODE_CONFIG_CONTENT'])['permission']
                    self.assertEqual(permissions['*'],'deny');self.assertEqual(permissions['edit']['*'],'deny')
                    self.assertTrue(any('native_continuation' in p for p in permissions['read']))
                    self.assertEqual({p for p,v in permissions['edit'].items() if v=='allow'},
                        {TEST_FILE,'./'+TEST_FILE,str(workspace/TEST_FILE),str(workspace/TEST_FILE).lstrip('/')})
                else:
                    policy=json.loads((evidence/'file-policy.json').read_text())
                    self.assertEqual(policy['write'],[TEST_FILE])
                    self.assertIn('workledger/native_continuation.py',policy['read'])
                for key in ('HOME','XDG_CONFIG_HOME','XDG_DATA_HOME','XDG_CACHE_HOME'):
                    self.assertTrue(Path(env[key]).is_relative_to(evidence))
                self.assertFalse(any(key in env for key in ('GEMINI_API_KEY','ANTHROPIC_API_KEY','OPENAI_API_KEY')))
