"""Bounded read-only projections, project boundaries and explicit native losses."""
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from workledger.assets import unpack_bundle
from workledger.native_session_auto import discover,export_session
from workledger.native_client_stores import read_session
from workledger.unified_transfer import export_transfer,verify_transfer,import_transfer


class NativeClientStoresTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix='owl-client-stores-')
        self.addCleanup(temp.cleanup);self.root=Path(temp.name).resolve()
        self.project=self.root/'project';self.project.mkdir();(self.project/'README.md').write_text('# Project\n')
        self.stores={a:self.root/a for a in ('claude','codex','gemini')}
        self.stores.update(opencode=self.root/'opencode/opencode.db',hermes=self.root/'hermes/state.db')
        for name in ('claude','codex','gemini'):self.stores[name].mkdir()
        self.patcher=patch('workledger.native_session_auto._stores',return_value=self.stores)
        self.patcher.start();self.addCleanup(self.patcher.stop)
        self.secret='sk-'+('Secret1234567890'*2)

    def gemini(self):
        directory=self.stores['gemini']/'project';(directory/'chats').mkdir(parents=True)
        (directory/'.project_root').write_text(str(self.project))
        self.gemini_path=directory/'chats/session-test.jsonl'
        self.gemini_rows=[{'sessionId':'session-1','projectHash':hashlib.sha256(str(self.project).encode()).hexdigest(),'kind':'main'},
            {'id':'u','type':'user','content':[{'text':'Continue '+self.secret}]},
            {'id':'a','type':'gemini','content':'Superseded','thoughts':['REASONING_SECRET']},
            {'$set':{'lastUpdated':'now'}},
            {'id':'a','type':'gemini','content':'Final agreed format','thoughts':['REASONING_SECRET']},
            {'id':'tool','type':'gemini','content':'','toolCalls':[{'result':'TOOL_SECRET'}]},
            {'id':'result','type':'user','content':[{'functionResponse':{'response':'TOOL_SECRET'}}]}]
        self.write_gemini();return self.gemini_path

    def write_gemini(self):self.gemini_path.write_text('\n'.join(json.dumps(r) for r in self.gemini_rows)+'\n')

    def opencode(self):
        path=self.stores['opencode'];path.parent.mkdir()
        c=sqlite3.connect(path)
        c.executescript('CREATE TABLE session(id TEXT PRIMARY KEY,directory TEXT,parent_id TEXT,revert TEXT,time_compacting INTEGER,time_archived INTEGER,api_key TEXT);'
            'CREATE TABLE message(id TEXT PRIMARY KEY,session_id TEXT,time_created INTEGER,data TEXT);'
            'CREATE TABLE part(id TEXT PRIMARY KEY,session_id TEXT,message_id TEXT,time_created INTEGER,data TEXT);')
        c.execute('INSERT INTO session VALUES(?,?,?,?,?,?,?)',('s',str(self.project),None,None,None,None,'STORE_AUTH_SECRET'))
        c.execute('INSERT INTO session VALUES(?,?,?,?,?,?,?)',('foreign',str(self.root/'other-project'),None,None,None,None,'FOREIGN_AUTH_SECRET'))
        for mid,sid,role,finish,parent in [('u','s','user',None,None),('a','s','assistant','stop','u'),('x','foreign','user',None,None)]:
            c.execute('INSERT INTO message VALUES(?,?,?,?)',(mid,sid,1 if mid=='u' else 2,json.dumps({'role':role,'finish':finish,'parentID':parent})))
        for pid,sid,mid,kind,text in [('p1','s','u','text','Continue '+self.secret),('p2','s','a','text','Final agreed format'),('p3','s','a','reasoning','REASONING_SECRET'),('p4','s','a','tool','TOOL_SECRET'),('px','foreign','x','text','FOREIGN_HISTORY_SECRET')]:
            c.execute('INSERT INTO part VALUES(?,?,?,?,?)',(pid,sid,mid,1,json.dumps({'type':kind,'text':text})))
        c.commit();c.close();return path

    def hermes(self):
        path=self.stores['hermes'];path.parent.mkdir()
        c=sqlite3.connect(path)
        c.executescript('CREATE TABLE sessions(id TEXT PRIMARY KEY,cwd TEXT,parent_session_id TEXT,archived INTEGER,model_config TEXT,system_prompt TEXT);'
            'CREATE TABLE messages(id INTEGER PRIMARY KEY,session_id TEXT,role TEXT,content TEXT,tool_calls TEXT,tool_call_id TEXT,reasoning TEXT,active INTEGER,compacted INTEGER,_compressed_summary INTEGER,finish_reason TEXT);')
        c.execute('INSERT INTO sessions VALUES(?,?,?,?,?,?)',('s',str(self.project),None,0,'STORE_AUTH_SECRET','SYSTEM_SECRET'))
        c.execute('INSERT INTO sessions VALUES(?,?,?,?,?,?)',('foreign',str(self.root/'other-project'),None,0,'FOREIGN_AUTH_SECRET','OTHER_SYSTEM'))
        for mid,sid,role,content,tools,reasoning in [(1,'s','user','Continue '+self.secret,None,None),(2,'s','assistant','Final agreed format',None,'REASONING_SECRET'),(3,'s','tool','TOOL_SECRET',None,None),(4,'s','assistant','Intermediate','[{"tool":"read"}]',None),(5,'foreign','user','FOREIGN_HISTORY_SECRET',None,None)]:
            c.execute('INSERT INTO messages VALUES(?,?,?,?,?,?,?,?,?,?,?)',(mid,sid,role,content,tools,None,reasoning,1,0,0,'stop'))
        c.commit();c.close();return path

    def export(self,agent):
        item=next(s for s in discover(self.project)['sessions'] if s['agent']==agent)
        path=self.root/(agent+'.owlpack')
        result=export_session(self.project,item['id'],'Continue',path,acknowledge_private_history=True)
        return result,unpack_bundle(path)[0]

    def test_all_formats_redact_and_omit_tools_reasoning_and_auth_metadata(self):
        for agent in ('gemini','opencode','hermes'):
            native=getattr(self,agent)();before=native.read_bytes()
            result,envelope=self.export(agent)
            self.assertEqual([m['role'] for m in envelope['messages']],['user','assistant'])
            self.assertEqual(envelope['messages'][-1]['content'],'Final agreed format')
            self.assertGreater(result['redaction_count'],0)
            combined=json.dumps(envelope)+json.dumps(result)
            for secret in (self.secret,'STORE_AUTH_SECRET','FOREIGN_HISTORY_SECRET','REASONING_SECRET','TOOL_SECRET','Superseded'):
                self.assertNotIn(secret,combined)
            self.assertEqual(native.read_bytes(),before)
            self.assertGreater(sum(result['omitted_native_records_or_blocks'].values()),0)
            self.assertFalse(result['native_session_resumed'])
            self.assertEqual(result['source_fingerprint_kind'],'native-file-bytes' if agent=='gemini' else 'selected-visible-session')

    def test_gemini_legacy_json_is_the_same_visible_projection(self):
        path=self.gemini();snapshot=self.gemini_rows[0].copy()
        snapshot['messages']=[self.gemini_rows[1],self.gemini_rows[4]]
        path.unlink();self.gemini_path=path.with_suffix('.json');self.gemini_path.write_text(json.dumps(snapshot))
        _,envelope=self.export('gemini');self.assertEqual(len(envelope['messages']),2)

    def test_gemini_wrong_project_and_semantic_patches_fail_before_output(self):
        self.gemini();self.gemini_rows[0]['projectHash']='0'*64;self.write_gemini()
        with self.assertRaisesRegex(ValueError,'project binding'):discover(self.project)
        self.gemini_rows[0]['projectHash']=hashlib.sha256(str(self.project).encode()).hexdigest()
        self.gemini_rows.append({'$set':{'messages':[]}});self.write_gemini()
        with self.assertRaisesRegex(ValueError,'semantic Gemini'):self.export('gemini')
        self.assertFalse((self.root/'gemini.owlpack').exists())

    def test_gemini_revision_cannot_change_role(self):
        self.gemini();self.gemini_rows.append({'id':'u','type':'gemini','content':'forged'})
        self.write_gemini()
        with self.assertRaisesRegex(ValueError,'role changed'):self.export('gemini')

    def test_unselected_project_is_not_disclosed(self):
        self.gemini();self.opencode();self.hermes()
        foreign=self.root/'unselected';foreign.mkdir()
        listing=discover(foreign)
        self.assertEqual(listing['total'],0)
        self.assertNotIn('Continue',json.dumps(listing))
        self.assertFalse(listing['private_message_bodies_in_discovery'])

    def test_sqlite_connection_is_read_only_and_auth_columns_are_never_requested(self):
        self.hermes();original=sqlite3.connect;connections=[]
        def connect(database,*args,**kwargs):
            self.assertIn('mode=ro',database)
            c=original(database,*args,**kwargs);connections.append(database)
            def authorize(action,table,column,*rest):
                if action==sqlite3.SQLITE_READ and column in ('model_config','system_prompt','api_key'):
                    return sqlite3.SQLITE_DENY
                return sqlite3.SQLITE_OK
            c.set_authorizer(authorize);return c
        with patch('workledger.native_client_stores.sqlite3.connect',side_effect=connect):
            _,envelope=self.export('hermes')
        self.assertTrue(connections);self.assertEqual(len(envelope['messages']),2)

    def test_live_wal_rows_are_visible_without_checkpoint_or_store_mutation(self):
        path=self.hermes();writer=sqlite3.connect(path)
        self.addCleanup(writer.close);writer.execute('PRAGMA journal_mode=WAL')
        writer.execute('INSERT INTO messages VALUES(?,?,?,?,?,?,?,?,?,?,?)',(6,'s','user','WAL-only user',None,None,None,1,0,0,None));writer.commit()
        before=path.read_bytes();_,envelope=self.export('hermes')
        self.assertEqual(envelope['messages'][-1]['content'],'WAL-only user')
        self.assertEqual(path.read_bytes(),before)

    def test_scope_is_rechecked_inside_selected_sqlite_snapshot(self):
        self.opencode()
        from workledger.native_client_stores import discover as store_discover
        candidates,loss=store_discover(self.project,self.stores);self.assertFalse(loss)
        c=sqlite3.connect(self.stores['opencode']);c.execute('UPDATE session SET directory=? WHERE id=?',(str(self.root/'other'),'s'));c.commit();c.close()
        with patch('workledger.native_client_stores.discover',return_value=(candidates,{})):
            with self.assertRaisesRegex(ValueError,'scope or lineage changed'):
                read_session(self.project,candidates[0]['id'],self.stores)

    def test_forked_and_archived_sessions_are_reported_not_merged(self):
        self.opencode();c=sqlite3.connect(self.stores['opencode']);c.execute("UPDATE session SET parent_id='another' WHERE id='s'");c.commit();c.close()
        listing=discover(self.project)
        self.assertEqual(listing['total'],0)
        self.assertEqual(listing['ignored']['oversized_or_unsupported'],1)

    def test_cross_message_part_links_fail_closed(self):
        self.opencode();c=sqlite3.connect(self.stores['opencode'])
        c.execute('UPDATE part SET data=? WHERE id=?',(json.dumps({'type':'text','text':'forged','messageID':'outside'}),'p2'));c.commit();c.close()
        with self.assertRaisesRegex(ValueError,'link mismatch'):self.export('opencode')
        self.assertFalse((self.root/'opencode.owlpack').exists())

    def test_compacted_active_hermes_history_is_not_called_complete(self):
        self.hermes();c=sqlite3.connect(self.stores['hermes']);c.execute('UPDATE messages SET compacted=1 WHERE id=2');c.commit();c.close()
        with self.assertRaisesRegex(ValueError,'compacted Hermes'):self.export('hermes')

    def test_source_change_during_export_prevents_publication(self):
        self.gemini()
        from workledger.native_session_auto import _redact
        changed=False
        def redact(text):
            nonlocal changed
            if not changed:
                changed=True;self.gemini_rows.append({'id':'new','type':'user','content':'new request'});self.write_gemini()
            return _redact(text)
        with patch('workledger.native_session_auto._redact',side_effect=redact):
            with self.assertRaisesRegex(ValueError,'changed while exporting'):self.export('gemini')
        self.assertFalse((self.root/'gemini.owlpack').exists())

    def test_sqlite_fingerprint_ignores_unselected_private_activity(self):
        self.opencode();item=discover(self.project)['sessions'][0]
        before=read_session(self.project,item['id'],self.stores)
        c=sqlite3.connect(self.stores['opencode'])
        c.execute('UPDATE part SET data=? WHERE session_id=?',
                  (json.dumps({'type':'text','text':'New unselected private request'}),'foreign'))
        c.commit();c.close()
        self.assertEqual(read_session(self.project,item['id'],self.stores),before)

    def test_oversized_native_file_and_sqlite_row_budget_prevent_output(self):
        path=self.gemini()
        with path.open('r+b') as stream:stream.truncate(64*1024*1024+1)
        with self.assertRaisesRegex(ValueError,'exceeds bounds'):discover(self.project)
        path.unlink();self.opencode()
        with patch('workledger.native_client_stores.MAX_ROWS',1):
            with self.assertRaisesRegex(ValueError,'row count'):self.export('opencode')
        self.assertFalse((self.root/'opencode.owlpack').exists())

    def test_sqlite_symlink_and_unsupported_schema_are_rejected(self):
        path=self.opencode();renamed=path.with_name('real.db');path.rename(renamed);path.symlink_to(renamed)
        with self.assertRaisesRegex(ValueError,'ordinary'):discover(self.project)
        path.unlink();renamed.rename(path)
        c=sqlite3.connect(path);c.execute('DROP TABLE session');c.commit();c.close()
        with self.assertRaisesRegex(ValueError,'schema'):discover(self.project)

    def test_unified_migration_verifies_three_native_formats_without_raw_stores(self):
        self.gemini();self.opencode();self.hermes()
        path=self.root/'all.owltransfer'
        result=export_transfer(self.project,path,'Continue',acknowledge_private_history=True)
        self.assertEqual(result['redacted_sessions'],3);self.assertEqual(result['visible_messages'],6)
        self.assertGreater(result['omitted_records_or_blocks'],0)
        self.assertEqual(verify_transfer(path)['redacted_sessions'],3)
        output=self.root/'imported';import_transfer(path,'codex',output)
        projections=list((output/'sessions').glob('*/OWL_VISIBLE_HISTORY.json'))
        self.assertEqual(len(projections),3)
        for projected in projections:
            value=projected.read_text()
            self.assertNotIn('STORE_AUTH_SECRET',value);self.assertNotIn(self.secret,value)
