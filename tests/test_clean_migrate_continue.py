"""Genuine PTY wizard regressions, no installation network or real model calls."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from qa_clean_migrate_continue import fixture,environment,fake_opencode,steps,terminal,verify,verify_prepared,hashes,PASSWORD


@unittest.skipUnless(os.name=='posix' and importlib.util.find_spec('cryptography'), 'PTY and secure extra required')
class CleanWizardTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='owl-pty-regression-')
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        self.home,self.parent,self.marker=fixture(self.root)
        self.env=environment(self.root,self.home)
        self.env['PYTHONPATH']=str(Path(__file__).resolve().parents[1])
        # Source entrypoint only for fast offline regressions; clean-install QA uses install.sh.
        self.entry=self.root/'owl'
        self.entry.write_text('#!'+sys.executable+'\nfrom workledger.public_cli import main\nraise SystemExit(main())\n')
        self.entry.chmod(0o700)
        self.env=fake_opencode(self.root,self.env)
        self.before=hashes(self.parent)

    def test_full_terminal_wizard_decrypts_once_and_continues_selected_project(self):
        code,transcript=terminal(self.entry,self.env,self.root,steps(self.parent),timeout=50)
        self.assertEqual(code,0,transcript[-1000:])
        self.assertNotIn(PASSWORD,transcript)
        self.assertNotIn(self.marker,transcript)
        self.assertEqual(transcript.count('New local OWL backup passphrase'),1)
        # A caller's checkout must not shadow the selected verification package.
        shadow=self.root/'shadow-checkout';(shadow/'workledger').mkdir(parents=True)
        (shadow/'workledger/__init__.py').write_text('raise RuntimeError("shadow checkout imported")\n')
        cwd=Path.cwd()
        try:
            os.chdir(shadow)
            result=verify(self.root,self.marker,self.env,python=sys.executable)
        finally:
            os.chdir(cwd)
        self.assertEqual(result['verified_recipient_workspaces'],4)
        self.assertEqual(hashes(self.parent),self.before)

    def test_native_failure_returns_nonzero_and_retains_verified_migration(self):
        client=self.root/'fake-bin/opencode'
        client.write_text('#!'+sys.executable+'\nimport sys\nsys.exit(7)\n')
        code,transcript=terminal(self.entry,self.env,self.root,steps(self.parent),timeout=50)
        self.assertEqual(code,2,transcript[-1000:])
        self.assertNotIn(PASSWORD,transcript)
        root=next((self.root/'config/transfers').glob('run-*'))
        self.assertTrue((root/'projects/READY.json').is_file())
        receipt=json.loads((root/'continuation/run/evidence/receipt.json').read_text())
        self.assertEqual(receipt['status'],'NATIVE_AGENT_EXITED_WITH_ERROR')
        self.assertEqual(hashes(self.parent),self.before)

    def test_declining_model_keeps_backup_and_prepares_task_without_starting_agent(self):
        plan=steps(self.parent)
        # Deferral finishes successfully with a reusable preparation.
        plan=plan[:10]+[('Type YES:','no')]
        code,transcript=terminal(self.entry,self.env,self.root,plan,timeout=50)
        self.assertEqual(code,0,transcript[-1000:])
        root=next((self.root/'config/transfers').glob('run-*'))
        self.assertTrue((root/'projects/backups/Tickets.owlsealed').is_file())
        self.assertTrue((root/'continuation/run/workspace/OWL_HANDOFF_CONTEXT.json').is_file())
        self.assertFalse((root/'continuation/run/evidence').exists())
        self.assertIn('7. Run prepared task',transcript)
        self.assertIn('Prepared without a model call',transcript)
        self.assertEqual(hashes(self.parent),self.before)

    def test_os_exec_refusal_returns_setup_status_and_saved_menu_recovers(self):
        client=self.root/'fake-bin/opencode';original=client.read_bytes()
        client.write_text('not a native executable\n')
        code,transcript=terminal(self.entry,self.env,self.root,steps(self.parent),timeout=50)
        self.assertEqual(code,2,transcript[-1000:])
        self.assertIn('Continuation: NATIVE_CLIENT_SETUP_REQUIRED',transcript)
        self.assertIn('Saved launch diagnostics:',transcript)
        self.assertIn('7. Run prepared task',transcript)
        self.assertNotIn(PASSWORD,transcript)
        transfer,_=verify_prepared(self.root,self.env,python=sys.executable)
        run=transfer/'continuation/run'
        self.assertFalse((run/'evidence').exists())
        diagnostic,=run.glob('setup-failure-*')
        retained=hashes(diagnostic)
        backups=hashes(transfer/'projects')
        client.write_bytes(original)
        plan=[('Choose:','7'),('Prepared continuation or migration folder:',str(transfer)),
              ('Run native opencode model now?','YES'),('Allow LOCAL changes','YES'),
              ('Type YES:','YES'),('New file paths to allow','src/tickets.py')]
        code,transcript=terminal(self.entry,self.env,self.root,plan,timeout=50)
        self.assertEqual(code,0,transcript[-1000:])
        self.assertNotIn('backup passphrase',transcript)
        self.assertEqual(hashes(diagnostic),retained)
        self.assertEqual(hashes(transfer/'projects'),backups)
        self.assertEqual(verify(self.root,self.marker,self.env,python=sys.executable)['independent_cases_passed'],3)
        self.assertEqual(hashes(self.parent),self.before)

    def assert_auth_block_keeps_transfer(self, agent):
        marker=self.root/'unexpected-model-invocation'
        status_args=['login','status'] if agent=='codex' else ['auth','status']
        client=self.root/'fake-bin'/agent
        client.write_text('#!'+sys.executable+'\nimport sys,pathlib\n'
                          f'if sys.argv[1:]=={status_args!r}: sys.exit(1)\n'
                          f'pathlib.Path({str(marker)!r}).touch()\nsys.exit(17)\n')
        client.chmod(0o700)
        sessions=hashes(self.home/'.codex')
        code,transcript=terminal(self.entry,self.env,self.root,steps(self.parent,agent=agent),timeout=50)
        self.assertEqual(code,2,transcript[-1000:])
        self.assertIn('Continuation: NEEDS_NATIVE_CLI_LOGIN',transcript)
        self.assertNotIn(PASSWORD,transcript)
        self.assertNotIn(self.marker,transcript)
        transfer,checked=verify_prepared(self.root,self.env,python=sys.executable)
        self.assertEqual(checked['library']['recipient_workspaces'],4)
        self.assertEqual(checked['workspace']['target'],agent)
        self.assertEqual(checked['workspace']['files_changed'],0)
        self.assertEqual(checked['workspace']['files_added'],0)
        self.assertFalse((transfer/'continuation/run/evidence').exists())
        self.assertFalse(marker.exists())
        self.assertEqual(hashes(self.parent),self.before)
        self.assertEqual(hashes(self.home/'.codex'),sessions)

    def test_codex_login_block_retains_verified_transfer_without_model(self):
        self.assert_auth_block_keeps_transfer('codex')

    def test_claude_login_block_retains_verified_transfer_without_model(self):
        self.assert_auth_block_keeps_transfer('claude')

    def test_login_then_prepared_menu_continues_without_second_transfer(self):
        self.assert_auth_block_keeps_transfer('claude')
        transfer=next((self.root/'config/transfers').glob('run-*'))
        backups=hashes(transfer/'projects')
        sessions=hashes(self.home/'.codex')
        calls=self.root/'synthetic-calls'
        client=self.root/'fake-bin/claude'
        client.write_text('#!'+sys.executable+'\nimport sys,json,pathlib\n'
            'if sys.argv[1:]==["auth","status"]: sys.exit(0)\n'
            f'with pathlib.Path({str(calls)!r}).open("a") as f: f.write("call\\n")\n'
            'p=pathlib.Path.cwd(); h=json.loads((p/"OWL_HANDOFF_CONTEXT.json").read_text())\n'
            'text=h["history"][0]["messages"][0]["content"]; prefix=text.split("prefix ")[1].split(",")[0]\n'
            '(p/"tickets.py").write_text("def ticket(n):\\n    return f\\\""+prefix+":{n+37:05d}\\\"\\n")\n'
            'print("Synthetic prepared-task subprocess completed")\n')
        plan=[('Choose:','7'),('Prepared continuation or migration folder:',str(transfer)),
              ('Run native claude model now?','YES'),('Allow LOCAL changes','YES'),('Type YES:','YES')]
        code,transcript=terminal(self.entry,self.env,self.root,plan,timeout=50)
        self.assertEqual(code,0,transcript[-1200:])
        self.assertNotIn('backup passphrase',transcript)
        self.assertNotIn(self.marker,transcript)
        self.assertEqual(verify(self.root,self.marker,self.env,python=sys.executable,agent='claude')['independent_cases_passed'],3)
        self.assertEqual(calls.read_text(),'call\n')
        again=[('Choose:','7'),('Prepared continuation or migration folder:',str(transfer)),('Choose:','0')]
        code,transcript=terminal(self.entry,self.env,self.root,again,timeout=50)
        self.assertIn('already attempted',transcript)
        self.assertEqual(calls.read_text(),'call\n')
        self.assertEqual(hashes(transfer/'projects'),backups)
        self.assertEqual(hashes(self.parent),self.before)
        self.assertEqual(hashes(self.home/'.codex'),sessions)


class MenuStatusTests(unittest.TestCase):
    def test_main_menu_propagates_native_setup_and_provider_failures(self):
        from workledger.public_cli import main
        for status in ('NATIVE_CLIENT_SETUP_REQUIRED','NATIVE_CLI_MISSING','NEEDS_NATIVE_CLI_LOGIN',
                       'NATIVE_AGENT_TIMED_OUT','CONTINUATION_UNAPPROVED_FILES_CREATED'):
            result={'status':status,'provider_call_attempted':status not in ('NATIVE_CLIENT_SETUP_REQUIRED','NATIVE_CLI_MISSING','NEEDS_NATIVE_CLI_LOGIN')}
            with self.subTest(status=status),patch('sys.stdin.isatty',return_value=True), \
                 patch('workledger.quickstart.wizard',return_value={'continuation':result}):
                self.assertEqual(main([]),2)
