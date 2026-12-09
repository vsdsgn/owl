"""Free first-use transfer: real archive/crypto checks, no fake model completion."""
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
import zipfile
from unittest.mock import patch

from qa_clean_migrate_continue import fixture, environment, hashes, PASSWORD
from workledger.quickstart import run_unified_migration, wizard
from workledger.native_continuation import inspect_pending
from workledger.library_migration import verify_library


@unittest.skipUnless(importlib.util.find_spec('cryptography'), 'secure extra required')
class FreeTransferTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='owl-free-transfer-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.home, self.parent, self.marker = fixture(self.root)
        self.env = patch.dict(os.environ, environment(self.root, self.home), clear=True)
        self.env.start(); self.addCleanup(self.env.stop)
        self.originals = hashes(self.parent), hashes(self.home)

    def transfer(self, answers, *, landing=False):
        out = io.StringIO()
        values = iter(answers)
        prompts = []
        def read(prompt):
            prompts.append(prompt)
            return next(values)
        # Even ambient credentials or an installed client cannot start inference.
        with patch('workledger.native_continuation.run', side_effect=AssertionError('native model started')), \
             patch('workledger.openrouter_continuation.run', side_effect=AssertionError('API started')), \
             patch('socket.socket', side_effect=AssertionError('network started')), \
             patch('workledger.quickstart.available_sources', side_effect=AssertionError('cloud exports read')):
            if landing:
                result = wizard(read, lambda _: PASSWORD, out, base=self.root/'config')
            else:
                result = run_unified_migration(read, lambda _: PASSWORD, out,
                                               base=self.root/'config', offline_only=True)
        self.assertFalse(any('API' in p or 'login' in p or 'model' in p for p in prompts))
        self.assertNotIn(self.marker, out.getvalue())
        self.assertEqual((hashes(self.parent), hashes(self.home)), self.originals)
        return result, out.getvalue()

    def check_result(self, result, target):
        self.assertEqual(result['network_calls'], 0)
        self.assertFalse(result['native_model_call_attempted'])
        task = Path(result['destination'])/'continuation/run'
        info = inspect_pending(task)
        self.assertEqual(info['target'], target)
        self.assertFalse((task/'evidence').exists())
        context = json.loads((task/'workspace/OWL_HANDOFF_CONTEXT.json').read_text())
        self.assertEqual(sum(len(s['messages']) for s in context['history']), 1)
        self.assertIn(self.marker, json.dumps(context))
        self.assertIn(str(task/'workspace'), Path(result['report']).read_text())
        self.assertEqual(verify_library(Path(result['destination'])/'projects', PASSWORD)['project_count'], 1)
        return task

    def test_enter_on_landing_discovers_transfers_and_saves_without_launch_prompt(self):
        result, text = self.transfer(['', '', '', '1', 'YES', ''], landing=True)
        task = self.check_result(result, 'claude')
        self.assertIn('No model was started', text)
        self.assertIn(str(task), text)
        self.assertLess(text.index('What will not transfer:'), text.index('Verified 1 recipient'))

    def test_all_five_recipients_prepare_without_auth_even_with_ambient_key(self):
        os.environ['GEMINI_API_KEY'] = 'not-a-real-key-never-use'
        for number, target in enumerate(('claude','codex','gemini','opencode','hermes'), 1):
            with self.subTest(target=target):
                result, _ = self.transfer(['project', str(self.parent/'Tickets'), str(number), 'YES', ''])
                self.check_result(result, target)

    def test_empty_discovery_falls_back_to_exact_project_without_restart(self):
        with patch('workledger.project_discovery.discover_projects', return_value={
                'projects':[], 'project_count':0, 'issues':[], 'scan_complete':True}):
            result, text = self.transfer(['', str(self.parent/'Tickets'), '2', 'YES', ''])
        self.check_result(result, 'codex')
        self.assertIn('No projects detected', text)

    def test_blank_exact_source_is_refused_before_creating_config(self):
        with self.assertRaisesRegex(ValueError, 'exact project folder required'):
            self.transfer(['project', ''])
        self.assertFalse((self.root/'config').exists())

    def test_declining_transfer_does_not_publish_or_prepare(self):
        with self.assertRaisesRegex(ValueError, 'cancelled'):
            self.transfer(['project', str(self.parent/'Tickets'), '1', 'no'])
        self.assertFalse((self.root/'config').exists())

    def test_multiple_recipients_rejected_in_simple_flow(self):
        result, text = self.transfer(['project', str(self.parent/'Tickets'), '1,2', '1', 'YES', ''])
        self.check_result(result, 'claude')
        self.assertIn('Enter one destination number', text)

    def test_claude_log_with_missing_previous_project_is_usable_in_saved_task(self):
        project = self.parent/'Tickets'
        old = self.root/'missing'/'Tickets'
        log = self.root/'selected.jsonl'
        message = 'Saved decisions from the original Claude Code working folder.'
        log.write_text(json.dumps({'type':'user','cwd':str(old),
                                   'message':{'role':'user','content':message}})+'\n')
        before = log.read_bytes()
        with patch('workledger.unified_transfer.discover',side_effect=AssertionError('ambient history scan')):
            result, text = self.transfer(['claude-log',str(project),str(log),str(old),'2','YES',''])
        task = Path(result['destination'])/'continuation/run'
        self.assertEqual(inspect_pending(task)['target'],'codex')
        self.assertEqual(result['network_calls'],0)
        self.assertFalse(result['native_model_call_attempted'])
        self.assertFalse((task/'evidence').exists())
        context = json.loads((task/'workspace/OWL_HANDOFF_CONTEXT.json').read_text())
        self.assertEqual([item['messages'] for item in context['history']],
                         [[{'role':'user','content':message}]])
        self.assertIn('only the selected Claude Code log',Path(result['report']).read_text())
        self.assertIn('Previous project binding',text)
        self.assertFalse(old.exists())
        self.assertEqual(log.read_bytes(),before)

    def test_claude_log_with_another_project_record_fails_without_publishing(self):
        project = self.parent/'Tickets'
        old = self.root/'missing'/'Tickets'
        log = self.root/'mixed.jsonl'
        log.write_text(''.join(json.dumps({'type':'user','cwd':str(cwd),
                             'message':{'role':'user','content':'An explicit historical record.'}})+'\n'
                    for cwd in (old,self.root/'unrelated')))
        before = log.read_bytes()
        with self.assertRaisesRegex(ValueError, 'outside selected project'):
            self.transfer(['claude-log',str(project),str(log),str(old),'2','YES'])
        self.assertEqual(log.read_bytes(),before)
        self.assertEqual(list((self.root/'config/transfers').iterdir()),[])


class OfflineCommandTests(unittest.TestCase):
    def test_offline_and_model_start_flags_cannot_be_combined(self):
        from workledger.quickstart import main
        with patch('workledger.quickstart.run_unified_migration') as transfer, \
             patch('sys.stderr', io.StringIO()), self.assertRaises(SystemExit):
            main(['--offline', '--continue-task'])
        transfer.assert_not_called()

    def test_offline_command_requires_terminal_before_scanning(self):
        from workledger.public_cli import main
        with patch('sys.stdin.isatty', return_value=False), \
             patch('sys.stderr', io.StringIO()), \
             patch('workledger.quickstart.run_unified_migration') as transfer:
            self.assertEqual(main(['migrate','--offline']), 2)
        transfer.assert_not_called()


@unittest.skipUnless(importlib.util.find_spec('cryptography'), 'secure extra required')
class FreeClaudeExportTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='owl-free-claude-export-')
        self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name).resolve()
        self.export=self.root/'claude.zip'
        with zipfile.ZipFile(self.export,'w') as archive:
            archive.writestr('conversations.json',json.dumps([{
                'uuid':'synthetic-chat','name':'Synthetic account task','project_uuid':'synthetic-project',
                'chat_messages':[{'sender':'human','text':'Keep the agreed acceptance criteria.'},
                                 {'sender':'assistant','text':'Use the preserved checklist.'}]}]))
            archive.writestr('projects.json',json.dumps([{'uuid':'synthetic-project',
                                  'name':'Synthetic project','description':'Retain project linkage'}]))
        self.before=self.export.read_bytes()
        self.env=patch.dict(os.environ,{'HOME':str(self.root),'OWL_CONFIG_HOME':str(self.root/'config')},clear=True)
        self.env.start();self.addCleanup(self.env.stop)

    def test_direct_export_in_short_wizard_preserves_supported_data_and_discloses_limits(self):
        from workledger.cloud_exports import verify_prepared
        out=io.StringIO();answers=iter(['','export',str(self.export),'','1','YES']);prompts=[]
        def read(prompt):
            prompts.append(prompt)
            if 'Type YES:' in prompt:
                self.assertIn('Original attachments, artifact contents/catalogs',out.getvalue())
            return next(answers)
        with patch('socket.socket',side_effect=AssertionError('network')), \
             patch('workledger.native_continuation.run',side_effect=AssertionError('model')), \
             patch('workledger.quickstart.available_sources',side_effect=AssertionError('registry')):
            result=wizard(read,lambda _:PASSWORD,out,base=self.root/'config')
        self.assertEqual(result['network_calls'],0);self.assertIsNone(result['continuation'])
        destination=Path(result['destination']);cloud=destination/'cloud'
        checked=verify_prepared(cloud/'all.owlcloudsealed',cloud/'recipients',PASSWORD)
        self.assertEqual(checked['local_workspaces'],1)
        context=json.loads((cloud/'recipients/claude/OWL_CLOUD_CONTEXT.json').read_text())
        self.assertEqual(len(context['projects']),1)
        self.assertEqual(len(context['conversations']),1)
        self.assertEqual(len(context['conversations'][0]['messages']),2)
        self.assertFalse((destination/'continuation').exists())
        self.assertEqual(self.export.read_bytes(),self.before)
        self.assertIn('no runnable native saved task',out.getvalue())
        self.assertIn('not chats/projects inside another Claude web account',Path(result['report']).read_text())
        self.assertFalse(any('model' in p.lower() or 'API' in p for p in prompts))

    def test_empty_export_path_refused_before_creating_registry_or_output(self):
        answers=iter(['export',''])
        with self.assertRaisesRegex(ValueError,'local Claude export file required'):
            run_unified_migration(lambda _:next(answers),lambda _:PASSWORD,io.StringIO(),
                                  base=self.root/'config',offline_only=True)
        self.assertFalse((self.root/'config').exists())

    def test_mixed_downloads_requires_explicit_selection_before_reading_history(self):
        downloads=self.root/'Downloads';downloads.mkdir()
        chosen=downloads/'personal.zip';chosen.write_bytes(self.before)
        other=downloads/'other.zip';other.write_bytes(self.before)
        os.utime(chosen,(1,1));os.utime(other,(2,2))
        (downloads/'member-manifest-example.json').write_text('manifest only')
        out=io.StringIO();answers=iter(['','export','','2','','1','YES'])
        from workledger import cloud_exports
        original=cloud_exports._load_source
        def only_selected(provider,path):
            self.assertEqual(path,chosen)
            return original(provider,path)
        with patch.object(cloud_exports,'_load_source',side_effect=only_selected), \
             patch('socket.socket',side_effect=AssertionError('network')):
            result=wizard(lambda _:next(answers),lambda _:PASSWORD,out,base=self.root/'config')
        self.assertEqual(result['recipient_contexts_verified'],1)
        self.assertIn('Found a member manifest',out.getvalue())
        self.assertEqual(chosen.read_bytes(),self.before)
        self.assertEqual(other.read_bytes(),self.before)

    def test_download_scan_checks_zip_directory_without_reading_member_contents(self):
        from workledger.cloud_exports import find_claude_downloads
        downloads=self.root/'Downloads';downloads.mkdir()
        (downloads/'candidate.zip').write_bytes(self.before)
        (downloads/'copy.zip').symlink_to(self.export)
        (downloads/'broken.zip').write_text('not a ZIP')
        with zipfile.ZipFile(downloads/'unrelated.zip','w') as archive:
            archive.writestr('artifacts.json','[]')
        with patch.object(zipfile.ZipFile,'open',side_effect=AssertionError('must not read candidate payload')):
            paths, manifest, truncated=find_claude_downloads(downloads)
        self.assertEqual(paths,[downloads/'candidate.zip'])
        self.assertFalse(manifest or truncated)

    def test_export_cannot_silently_mix_with_local_source(self):
        answers=iter(['auto,export'])
        with self.assertRaisesRegex(ValueError,'choose a Claude export or local project'):
            run_unified_migration(lambda _:next(answers),lambda _:PASSWORD,io.StringIO(),
                                  base=self.root/'config',offline_only=True)
        self.assertFalse((self.root/'config').exists())
