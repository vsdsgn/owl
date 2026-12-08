"""Real-project QA isolation and the history-only acceptance decisions, no models."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

from qa_real_owl_handoff import DECISION_CHECKS, TASKS, compatible_source, main, plan, source_command, source_session
from workledger.native_continuation import _cli_args, TIMEOUT_SECONDS
from qa.rc_review.linux_acceptance import auto_project_number, verify_auto_selection


class RealOWLTaskTests(unittest.TestCase):
    def test_prepare_only_plans_stop_before_edit_or_model_approval(self):
        for target,number in (('gemini','1'),('hermes','3')):
            steps=plan(Path('/isolated/source'),target,'Continue','1',prepare_only=True)
            self.assertEqual(dict(steps)['Source numbers'],'auto')
            self.assertEqual(dict(steps)['Continue in:'],number)
            self.assertEqual(steps[-1],('Start a native model with this project and history?','no'))
            self.assertFalse(any('Allow edits' in prompt or 'New file paths' in prompt for prompt,_ in steps))

    def test_prepare_only_never_bypasses_source_inference_consent(self):
        with patch('sys.argv',['qa_real_owl_handoff.py','--direction','codex-gemini','--prepare-only']), \
             patch('qa_real_owl_handoff.source_phase') as source, contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as stopped:main()
        self.assertEqual(stopped.exception.code,2);source.assert_not_called()

    def test_deferred_handoff_does_not_require_live_consent(self):
        with patch('sys.argv',['qa_real_owl_handoff.py','--direction','codex-hermes','--phase','handoff',
                               '--auto-source','--prepare-only','--evidence-root','/isolated/source']), \
             patch('qa_real_owl_handoff.handoff_phase') as handoff, \
             patch('qa_real_owl_handoff.source_phase') as source:
            main()
        self.assertTrue(handoff.call_args.args[0].prepare_only);source.assert_not_called()

    def test_auto_plans_select_each_native_recipient_without_a_source_folder(self):
        for target,number in (('claude','1'),('codex','2')):
            steps=dict(plan(Path('/isolated/sources'),target,'Continue the agreed task','2'))
            self.assertEqual(steps['Source numbers'],'auto')
            self.assertEqual(steps['Detected project numbers'],'2')
            self.assertEqual(steps['Continue in:'],number)
            self.assertNotIn('Parent directory containing local project folders:',steps)

    def test_auto_catalog_requires_the_actual_source_client_and_unique_project(self):
        project=Path('/isolated/OWL')
        for client in ('codex','claude'):
            row={'path':str(project),'clients':[client]}
            catalog={'status':'LOCAL_PROJECT_CANDIDATES','projects':[{'path':'/other','clients':[client]},row]}
            self.assertEqual(auto_project_number(catalog,project,client),'2')
            with self.assertRaises(ValueError):auto_project_number(catalog,project,'opencode')
            catalog['projects'].append(row)
            with self.assertRaises(ValueError):auto_project_number(catalog,project,client)

    def test_saved_auto_proof_accepts_terminal_and_file_newlines_but_refuses_manual_selection(self):
        project=Path('/isolated/OWL')
        for client in ('codex','claude'):
            catalog={'status':'LOCAL_PROJECT_CANDIDATES','projects':[{'path':str(project),'clients':[client]}]}
            for newline in ('\n','\r\n'):
                text=newline.join(('Source numbers: auto','Detected project numbers: 1',''))
                verify_auto_selection(catalog,project,text,client)
                for invalid in (text.replace(': auto',': 1'),text.replace('numbers: 1','numbers: 2'),
                                text+'Parent directory containing local project folders: /isolated'):
                    with self.assertRaises(ValueError):verify_auto_selection(catalog,project,invalid,client)

    def test_auto_flag_never_regenerates_a_source_session(self):
        with patch('sys.argv',['qa_real_owl_handoff.py','--live','--direction','codex-claude','--auto-source']), \
             patch('qa_real_owl_handoff.source_phase') as source, contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as stopped:main()
        self.assertEqual(stopped.exception.code,2);source.assert_not_called()

    def test_check_reverifies_saved_attempt_without_install_or_native_handoff(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            (root/'attempts/saved').mkdir(parents=True)
            (root/'attempts/saved/wizard-exit.json').write_text('{}')
            with patch('sys.argv',['qa_real_owl_handoff.py','--direction','codex-claude','--phase','check',
                                   '--evidence-root',name,'--attempt','saved']), \
                 patch('qa_real_owl_handoff.verify_handoff') as verify, \
                 patch('qa_real_owl_handoff.source_phase') as source, \
                 patch('qa_real_owl_handoff.handoff_phase') as handoff:
                main()
            self.assertEqual(verify.call_args.args[:3],(root.resolve(),root.resolve()/'attempts/saved','codex-claude'))
            source.assert_not_called();handoff.assert_not_called()

    def test_legacy_saved_evidence_keeps_its_original_decision_only_check(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);(root/'result.json').write_text(json.dumps({'status':'historical'}))
            with patch('sys.argv',['qa_real_owl_handoff.py','--direction','claude-codex','--phase','check',
                                   '--evidence-root',name]), \
                 patch('qa_real_owl_handoff.check_decision',return_value={'independent_history_decision_cases':10}) as check, \
                 patch('qa_real_owl_handoff.verify_handoff') as full, \
                 patch('qa_real_owl_handoff.handoff_phase') as handoff, contextlib.redirect_stdout(io.StringIO()):
                main()
            check.assert_called_once();full.assert_not_called();handoff.assert_not_called()
            saved=json.loads((root/'result.json').read_text())
            self.assertEqual(saved['status'],'historical')
            self.assertEqual(saved['independent_history_decision_cases'],10)
            self.assertNotIn('automatic_source_selected',saved)

    def test_missing_live_consent_starts_neither_git_nor_client(self):
        with patch('sys.argv',['qa_real_owl_handoff.py','--direction','codex-claude']), \
             patch('qa_real_owl_handoff.subprocess.run') as native, \
             patch('qa_real_owl_handoff.subprocess.check_output') as git, \
             contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as stopped:main()
        self.assertEqual(stopped.exception.code,2);native.assert_not_called();git.assert_not_called()

    def test_source_persists_only_new_session_recipient_keeps_its_existing_isolation(self):
        for agent in ('codex','claude'):
            command=source_command(agent,Path('/copy/OWL'),'Task',Path('/evidence'),str(uuid.uuid4()))
            recipient=_cli_args(agent,Path('/copy/OWL'),'Task',Path('/evidence'),allow_write=True)
            if agent=='codex':
                self.assertNotIn('--ephemeral',command);self.assertIn('--ephemeral',recipient)
                self.assertIn('--json',command)
                self.assertIn('--ignore-user-config',command)
            else:
                self.assertNotIn('--no-session-persistence',command)
                self.assertIn('--no-session-persistence',recipient)
                self.assertIn('--session-id',command)
                for flag in ('--restricted','--safe-mode','--strict-mcp-config'):
                    self.assertIn(flag,command)
                turns=int(recipient[recipient.index('--max-turns')+1])
                self.assertGreaterEqual(turns,10)  # 5 exhausted itself before a real OWL edit.
                self.assertLessEqual(turns,12)
                self.assertEqual(TIMEOUT_SECONDS,150)

    def test_native_session_lookup_selects_only_the_new_uuid_and_handles_midnight(self):
        with tempfile.TemporaryDirectory(prefix='owl-native-lookup-') as name:
            root=Path(name);sid=str(uuid.uuid4());args=argparse.Namespace(
                codex_home=root/'codex',claude_auth_home=root/'personal',claude_config_dir=None)
            day=args.codex_home/'sessions/2026/11/15';day.mkdir(parents=True)
            selected=day/('rollout-date-'+sid+'.jsonl');selected.write_text('new test session')
            (day/('rollout-date-'+str(uuid.uuid4())+'.jsonl')).write_text('unselected history')
            self.assertEqual(source_session('codex',root/'OWL',sid,args,['2026/11/14','2026/11/15']),selected)
            with self.assertRaises(ValueError):source_session('codex',root,'../*',args,['2026/11/15'])

    def test_one_project_wizard_plan_selects_the_actual_recipient(self):
        for target,number in (('claude','1'),('codex','2')):
            steps=plan(Path('/private/copies'),target,'Continue agreed task')
            self.assertEqual(dict(steps)['Recipient numbers'],'1,2')
            self.assertEqual(dict(steps)['Continue in:'],number)
            self.assertFalse(any('Project to continue:' in q for q,_ in steps))

    def test_three_client_plan_selects_exact_target_and_declines_new_files(self):
        for target,number in (('gemini','1'),('opencode','2'),('hermes','3')):
            steps=plan(Path('/private/copies'),target,'Continue agreed task')
            self.assertEqual(dict(steps)['Recipient numbers'],'3,4,5')
            self.assertEqual(dict(steps)['Continue in:'],number)
            self.assertEqual(steps[-1],('New file paths to allow',''))

    def test_reused_source_must_describe_same_real_task_not_just_same_agent(self):
        for target in ('gemini','opencode','hermes'):
            direction='codex-'+target
            self.assertTrue(compatible_source({'direction':'codex-claude'},direction))
            self.assertFalse(compatible_source({'direction':'claude-codex'},direction))
            self.assertFalse(compatible_source({'direction':'unknown'},direction))
            self.assertEqual(TASKS[direction]['decision_check'],'codex-claude')

    def test_claude_routes_reuse_only_the_matching_genuine_selection_task(self):
        for target in ('gemini','opencode','hermes'):
            direction='claude-'+target
            self.assertTrue(compatible_source({'direction':'claude-codex'},direction))
            self.assertFalse(compatible_source({'direction':'codex-claude'},direction))
            self.assertFalse(compatible_source({'direction':'unknown'},direction))
            self.assertEqual(TASKS[direction]['source'],'claude')
            self.assertEqual(TASKS[direction]['changed_file'],'workledger/quickstart.py')
            self.assertEqual(TASKS[direction]['decision_check'],'claude-codex')
            self.assertNotIn(TASKS[direction]['agreement'],TASKS[direction]['goal'])

    def test_new_claude_directions_require_live_consent_before_any_work(self):
        for target in ('gemini','opencode','hermes'):
            with patch('sys.argv',['qa_real_owl_handoff.py','--direction','claude-'+target,'--phase','handoff',
                                   '--evidence-root','/private/source']), \
                 patch('qa_real_owl_handoff.handoff_phase') as native, \
                 contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as stopped:main()
            self.assertEqual(stopped.exception.code,2);native.assert_not_called()

    def test_independent_history_decisions_against_the_working_product(self):
        repo=Path(__file__).resolve().parents[1]
        env={k:v for k,v in os.environ.items() if k in ('PATH','HOME','TMPDIR','LANG')}
        for direction,cases in (('codex-claude',3),('claude-codex',10)):
            checked=subprocess.run([sys.executable,'-B','-c',DECISION_CHECKS[direction]],
                                   cwd=repo,env=env,capture_output=True,text=True,timeout=20)
            self.assertEqual(checked.returncode,0,checked.stderr)
            self.assertEqual(json.loads(checked.stdout)['independent_history_decision_cases'],cases)
