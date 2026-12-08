"""Large-history fixtures prove framing, project scope and fail-closed bounds."""
import copy
import io
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from workledger import native_session_auto as native
from workledger.codex_project_source import project_files
from workledger.history_text import frame_message,original_messages
from workledger.native_continuation import prepare,inspect_pending,HISTORY_INDEX,HISTORY_VIEW,_cli_args
from workledger.unified_transfer import export_transfer,verify_transfer


class LargeCodexHistoryTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix='owl-large-codex-');self.addCleanup(temp.cleanup)
        self.root=Path(temp.name).resolve();self.home=self.root/'home'
        self.store=self.home/'.codex/sessions';self.store.mkdir(parents=True)
        self.project=self.root/'project';self.project.mkdir();(self.project/'README.md').write_text('Source')
        self.index=self.home/'.codex/state_5.sqlite'
        with sqlite3.connect(self.index) as c:
            c.execute('CREATE TABLE threads(id TEXT,rollout_path TEXT,cwd TEXT,archived INTEGER)')
        c.close()
        env=patch.dict(os.environ,{'HOME':str(self.home)},clear=True);env.start();self.addCleanup(env.stop)

    def session(self,n,text='Continue',cwd=None):
        cwd=self.project if cwd is None else cwd
        path=self.store/f'{n}.jsonl'
        path.write_text(json.dumps({'type':'session_meta','payload':{'cwd':str(cwd)}})+'\n'+
            json.dumps({'type':'response_item','payload':{'type':'message','role':'user',
                'content':[{'type':'input_text','text':text}]}})+'\n')
        with sqlite3.connect(self.index) as c:
            c.execute('INSERT INTO threads VALUES(?,?,?,0)',(str(n),str(path),str(cwd)))
        c.close();return path

    def test_all_49_sessions_large_messages_and_over_4mib_combined_prepare_for_claude(self):
        expected={}
        for n in range(49):
            text=('😀 quoted " \\ line\n'*6000 if n==0 else 'text-'+str(n)+' '+('x'*100000))
            path=self.session(n,text)
            identity=native.digest(('codex:'+str(path)).encode())[:20]
            expected[identity]=[{'role':'user','content':text}]
        archive=self.root/'source.owltransfer';dest=self.root/'run'
        with self.assertRaisesRegex(ValueError,'more matching sessions'):
            export_transfer(self.project,archive,'Continue all',acknowledge_private_history=True,
                            source_agent='codex',max_sessions=12)
        self.assertFalse(archive.exists())
        with patch('workledger.native_session_auto._stores',side_effect=AssertionError('other stores')), \
             patch('workledger.native_continuation._run_native',side_effect=AssertionError('model')):
            result=export_transfer(self.project,archive,'Continue all',acknowledge_private_history=True,source_agent='codex')
            self.assertEqual(result['redacted_sessions'],49);self.assertEqual(result['visible_messages'],49)
            prepare(archive,'claude',dest,'Continue',acknowledge_private_history=True)
            self.assertEqual(inspect_pending(dest)['history_sessions'],49)
        context=json.loads((dest/'workspace/OWL_HANDOFF_CONTEXT.json').read_text())
        self.assertEqual({s['portable_session_id']:s['messages'] for s in context['history']},expected)
        index=json.loads((dest/'workspace'/HISTORY_INDEX).read_text())
        self.assertEqual(len(index['sessions']),49)
        lines=(dest/'workspace'/HISTORY_VIEW).read_text().splitlines()
        for entry in index['sessions']:
            section=lines[entry['start_line']-1:entry['end_line']]
            restored=''.join(json.loads(line) for line in section if line.startswith('"'))
            self.assertEqual(restored,expected[entry['portable_session_id']][0]['content'])
        self.assertFalse((dest/'evidence').exists())
        command=_cli_args('claude',dest/'workspace','Continue',dest/'evidence')
        prompt=command[-1]
        self.assertIn('--safe-mode',command)
        self.assertIn('Read OWL_HANDOFF_INDEX.json first',prompt)
        self.assertIn('needed session line ranges',prompt)
        self.assertIn('Do not read the entire large history',prompt)
        path=dest/'workspace'/HISTORY_INDEX;path.write_text('{}')
        with self.assertRaises(ValueError):inspect_pending(dest)

    def test_small_or_legacy_history_does_not_request_missing_index(self):
        for view in (False, True):
            workspace=self.root/str(view);workspace.mkdir()
            if view:(workspace/HISTORY_VIEW).write_text('Short visible history')
            prompt=_cli_args('claude',workspace,'Continue',self.root/'evidence')[-1]
            self.assertNotIn(HISTORY_INDEX,prompt)
            self.assertIn('Read OWL_HANDOFF_TASK.json and '+
                          (HISTORY_VIEW if view else 'OWL_HANDOFF_CONTEXT.json')+
                          ' first for the active task and transferred history',prompt)

    def test_source_larger_than_64mib_is_streamed_without_copying_raw_log(self):
        path=self.session('large','Keep the visible requirement')
        ignored=json.dumps({'type':'event_msg','payload':{'type':'tool_result','text':'z'*(1024*1024)}})+'\n'
        with path.open('a') as f:
            for _ in range(65):f.write(ignored)
        original_read=Path.read_bytes
        def guarded(p,*args,**kwargs):
            if p==path:raise AssertionError('whole raw source read')
            return original_read(p,*args,**kwargs)
        with patch.object(Path,'read_bytes',guarded):
            result=native.export_file_session(self.project,path,'codex','Continue',self.root/'visible.owlpack',acknowledge_private_history=True)
        self.assertEqual(result['messages'],1)
        self.assertEqual(result['omitted_native_records_or_blocks']['event_msg'],65)
        self.assertLess((self.root/'visible.owlpack').stat().st_size,10000)

    def test_corrupt_index_is_a_safe_refusal_without_repair_or_sidecars(self):
        self.index.write_bytes(b'not a SQLite database')
        before={p.name:p.read_bytes() for p in self.index.parent.iterdir() if p.is_file()}
        with self.assertRaisesRegex(ValueError,'Codex project index could not be read'):
            project_files(self.project)
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.index.parent.iterdir() if p.is_file()})

    def test_connect_and_query_errors_hide_private_details_and_close_connections(self):
        detail='SELECT private_secret FROM /private/personal/path'
        for connection_failure in (True,False):
            conn=MagicMock();conn.__enter__.return_value=conn
            conn.execute.side_effect=sqlite3.DatabaseError(detail)
            options=({'side_effect':sqlite3.OperationalError(detail)} if connection_failure
                     else {'return_value':conn})
            with self.subTest(connect=connection_failure):
                with patch('workledger.codex_project_source.sqlite3.connect',**options), \
                     self.assertRaises(ValueError) as caught:
                    project_files(self.project)
                self.assertIn('could not be read',str(caught.exception))
                self.assertNotIn(detail,str(caught.exception))
                self.assertIsNone(caught.exception.__cause__)
                self.assertTrue(caught.exception.__suppress_context__)
                if not connection_failure:conn.close.assert_called_once_with()

    def test_unsupported_schema_keeps_specific_refusal(self):
        with sqlite3.connect(self.index) as c:c.execute('ALTER TABLE threads RENAME COLUMN cwd TO unsupported')
        c.close()
        with self.assertRaisesRegex(ValueError,'Unsupported Codex thread index schema'):
            project_files(self.project)

    def test_corrupt_index_returns_to_wizard_without_other_store_scan_or_password(self):
        from workledger.quickstart import wizard
        self.index.write_bytes(b'not a SQLite database');before=self.index.read_bytes()
        answers=iter(['6','project',str(self.project),'codex','0']);output=io.StringIO()
        with patch('workledger.native_session_auto._stores',side_effect=AssertionError('other store')):
            result=wizard(lambda prompt:next(answers),
                          lambda prompt:(_ for _ in ()).throw(AssertionError('password')),
                          output,base=self.root/'owl-config')
        self.assertEqual(result['status'],'OWL_EXITED')
        self.assertIn('Codex project index could not be read',output.getvalue())
        self.assertNotIn('Traceback',output.getvalue())
        self.assertNotIn('file is not a database',output.getvalue())
        self.assertEqual(self.index.read_bytes(),before)
        self.assertFalse(list(self.root.rglob('*.owltransfer')))

    def test_index_scopes_source_before_opening_any_unrelated_chat(self):
        good=self.session('good');other=self.session('corporate','DO_NOT_READ',cwd=self.root/'outside')
        old=Path.open
        def guarded(p,*a,**kw):
            if p==other:raise AssertionError('unrelated body read')
            return old(p,*a,**kw)
        with patch.object(Path,'open',guarded):self.assertEqual(project_files(self.project),[good])

    def test_every_session_record_must_still_belong_to_selected_project(self):
        path=self.session('changed')
        with path.open('a') as f:f.write(json.dumps({'type':'session_meta','payload':{'cwd':str(self.root/'other')}})+'\n')
        output=self.root/'bad.owlpack'
        with self.assertRaisesRegex(ValueError,'outside selected'):
            native.export_file_session(self.project,path,'codex','Continue',output,acknowledge_private_history=True)
        self.assertFalse(output.exists())

    def test_redaction_precedes_unicode_framing_and_original_text_reconstructs(self):
        secret='sk-'+('Secret1234567890'*2)
        text='😀'*99999+secret+'\n'+('q'*150000)
        path=self.session('redact',text);out=self.root/'safe.owlpack'
        native.export_file_session(self.project,path,'codex','Continue',out,acknowledge_private_history=True)
        from workledger.assets import unpack_bundle
        env,_,_=unpack_bundle(out)
        self.assertTrue(all(len(m['content'])<=100000 for m in env['messages']))
        actual=original_messages(env)[0]['content']
        self.assertEqual(actual,native._redact(text)[0]);self.assertNotIn(secret,actual)

    def test_fragment_sequence_and_single_message_limit_are_fail_closed(self):
        framed=frame_message('user','x'*250000,0)
        for altered in (framed[:-1],list(reversed(framed))):
            with self.assertRaises(ValueError):original_messages({'messages':altered})
        bad=copy.deepcopy(framed);bad[1]['role']='assistant'
        with self.assertRaises(ValueError):original_messages({'messages':bad})
        with self.assertRaisesRegex(ValueError,'bound'):
            frame_message('user','x'*(1024*1024+1),0)

    def test_index_cannot_redirect_paths_or_use_a_view(self):
        path=self.session('unsafe')
        with sqlite3.connect(self.index) as c:
            c.execute('UPDATE threads SET rollout_path=?',(str(self.root/'outside.jsonl'),))
        c.close()
        with self.assertRaisesRegex(ValueError,'unsafe'):project_files(self.project)
        with sqlite3.connect(self.index) as c:
            c.execute('ALTER TABLE threads RENAME TO private');c.execute('CREATE VIEW threads AS SELECT * FROM private')
        c.close()
        with self.assertRaisesRegex(ValueError,'real table'):project_files(self.project)

    def test_source_mutation_and_line_limits_do_not_publish_a_partial_session(self):
        path=self.session('bounded');out=self.root/'not-published.owlpack'
        with patch('workledger.native_session_auto._source_hash',side_effect=['before','changed']):
            with self.assertRaisesRegex(ValueError,'changed while exporting'):
                native.export_file_session(self.project,path,'codex','Continue',out,acknowledge_private_history=True)
        self.assertFalse(out.exists())
        with patch('workledger.native_session_auto.MAX_LINE',20):
            with self.assertRaisesRegex(ValueError,'bounds'):
                native.export_file_session(self.project,path,'codex','Continue',out,acknowledge_private_history=True)
        self.assertFalse(out.exists())

    def test_indexed_session_without_visible_text_is_retained_without_invented_messages(self):
        path=self.session('empty');path.write_text(json.dumps({'type':'session_meta','payload':{'cwd':str(self.project)}})+'\n'+
            json.dumps({'type':'response_item','payload':{'type':'reasoning','summary':'DO_NOT_COPY'}})+'\n')
        with self.assertRaisesRegex(ValueError,'no visible supported messages'):
            native.export_file_session(self.project,path,'codex','Continue',self.root/'strict.owlpack',acknowledge_private_history=True)
        archive=self.root/'source.owltransfer'
        result=export_transfer(self.project,archive,'Continue',source_agent='codex',acknowledge_private_history=True)
        self.assertEqual(result['redacted_sessions'],1)
        self.assertEqual(result['visible_messages'],0)
        self.assertEqual(result['sessions_without_visible_messages'],1)
        dest=self.root/'run';prepare(archive,'claude',dest,'Continue',acknowledge_private_history=True)
        self.assertEqual(inspect_pending(dest)['history_sessions'],1)
        context=(dest/'workspace/OWL_HANDOFF_CONTEXT.json').read_text()
        self.assertNotIn('DO_NOT_COPY',context)
        self.assertEqual(json.loads(context)['history'][0]['messages'],[])

    def test_exact_project_wizard_exports_all_indexed_codex_sessions_and_defers_claude(self):
        import io
        from workledger.quickstart import run_unified_migration
        self.session('one');self.session('two')
        config=self.root/'config'
        answers=iter(['project',str(self.project),'codex','1','YES','Continue this project','no'])
        password='Local isolated fixture passphrase for test only'
        with patch.dict(os.environ,{'OWL_CONFIG_HOME':str(config)}), \
             patch('workledger.project_discovery.discover_projects',side_effect=AssertionError('broad scan')), \
             patch('workledger.native_session_auto._iter_jsonl',side_effect=AssertionError('other client body scan')), \
             patch('workledger.native_continuation._run_native',side_effect=AssertionError('model')):
            result=run_unified_migration(lambda _:next(answers),lambda _:password,io.StringIO(),continue_after=True)
        self.assertFalse(result['native_model_call_attempted'])
        info=inspect_pending(result['destination']);self.assertEqual(info['target'],'claude')
        self.assertEqual(info['history_sessions'],2)


if __name__=='__main__':unittest.main()
