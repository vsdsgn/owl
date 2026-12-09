"""Real local byte preservation and conservative reference matching; no clients/models."""
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from workledger import resource_inventory as resources
from workledger.portable import canonical, digest


class ResourceInventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='owl-resources-')
        self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name).resolve()
        self.source=self.root/'input';self.source.mkdir()
        self.output=self.root/'kit'

    def file(self,name,data=b'available resource'):
        path=self.source/name;path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data if isinstance(data,bytes) else data.encode());return path

    def zip(self,entries,name='export.zip'):
        path=self.root/name
        with zipfile.ZipFile(path,'w') as archive:
            for key,value in entries.items():
                archive.writestr(key,canonical(value) if isinstance(value,(dict,list)) else value)
        return path

    def preserve(self,sources,copies=()):
        before=resources.preview(sources,copies)
        with patch('socket.socket',side_effect=AssertionError('network')), \
             patch('subprocess.run',side_effect=AssertionError('external process')):
            result=resources.save(sources,self.output,copies=copies,approve_private_resources=True,
                                  review_sha256=before['review_sha256'])
        self.assertEqual(result['status'],'VERIFIED_LOCAL_RESOURCE_KIT')
        data=json.loads((self.output/'inventory.json').read_text())
        for row in data['files']:
            if row['status']=='available':
                raw=(self.output/row['saved_path']).read_bytes()
                self.assertEqual(hashlib.sha256(raw).hexdigest(),row['sha256'])
                self.assertEqual(len(raw),row['size'])
                self.assertEqual((self.output/row['saved_path']).stat().st_mode&0o777,0o600)
        return before,data,result

    def test_claude_zip_preserves_bytes_snapshots_and_reports_missing(self):
        pdf=b'%PDF-1.7\nSynthetic byte fixture; not a rendered PDF\n'
        source=self.zip({'artifacts.json':[
            {'id':'hosted','title':'Hosted','url':'https://claude.ai/artifacts/demo?secret=do-not-copy-query#private'},
            {'uuid':'snapshot','filename':'app.html','content':'<h1>Historical supplied content</h1>'},
            {'id':'available','file_path':'files/report.pdf','sha256':digest(pdf)},
            {'file_path':'files/missing.pdf'},
            {'file_path':'files/report.pdf','sha256':'f'*64}],
            'files/report.pdf':pdf,'conversations.json':[]})
        original=source.read_bytes();_,data,result=self.preserve([('claude',source)])
        states={r['status'] for r in data['references']}
        self.assertTrue({'link_only','snapshot_only','available_hash','missing','hash_mismatch'}<=states)
        self.assertEqual(result['saved_unique_files'],2)
        self.assertEqual(source.read_bytes(),original)
        self.assertNotIn('do-not-copy-query',(self.output/'inventory.json').read_text())
        self.assertIn('link_only',(self.output/'RESOURCE_REPORT.txt').read_text())
        self.assertEqual(data['account_completeness'],'unknown')
        self.assertFalse(data['native_session_restored'])

    def test_chatgpt_file_service_identifier_is_local_association_not_download(self):
        source=self.zip({'conversations.json':[{'mapping':{'a':{'message':{
            'metadata':{'attachments':[{'id':'file-demo','name':'report.pdf'}]},
            'content':{'parts':[{'asset_pointer':'file-service://file-demo'}]}}}}}],
            'file-demo-report.pdf':b'%PDF-local-bytes'})
        _,data,_=self.preserve([('gpt',source)])
        self.assertEqual({r['status'] for r in data['references']},{'available_id'})
        self.assertEqual({s['provider'] for s in data['sources']},{'chatgpt'})

    def test_codex_jsonl_and_cursor_json_only_read_supplied_paths(self):
        for provider in ('codex','cursor','opencode','hermes'):
            with self.subTest(provider=provider):
                folder=self.source/provider;folder.mkdir()
                (folder/'artifact.txt').write_text('actual locally available file')
                event={'type':'function_call','name':'read_file',
                       'arguments':json.dumps({'file_path':'artifact.txt','content':'untrusted proposed text'})}
                (folder/'session.jsonl').write_text(json.dumps(event)+'\n')
                data=resources.preview([(provider,folder)])['inventory']
                self.assertTrue(any(r['status']=='available_path' for r in data['references']))
                self.assertEqual(data['counts']['available_files'],1)
                self.assertFalse(any(f['origin']=='historical_tool_payload' for f in data['files']))
                self.assertFalse((folder/'untrusted proposed text').exists())

    def test_gemini_file_data_remote_uri_is_only_link(self):
        source=self.file('chat.json',json.dumps({'messages':[{'parts':[{
            'fileData':{'fileUri':'https://example.invalid/file.pdf?signature=private-access'}}]}]}))
        _,data,result=self.preserve([('gemini',source)])
        self.assertEqual(result['saved_unique_files'],0)
        self.assertEqual(data['references'][0]['status'],'link_only')
        self.assertNotIn('private-access',(self.output/'inventory.json').read_text())

    def test_cursor_markdown_and_html_links_resolve_within_supplied_folder(self):
        self.file('chats/export.md','![preview](../assets/picture.png)\n[missing](../assets/gone.pdf)\n')
        self.file('assets/picture.png',b'\x89PNG fixture')
        self.file('pages/artifact.html','<img src="../assets/picture.png"><script src="https://example.invalid/runtime.js"></script>')
        _,data,_=self.preserve([('cursor',self.source)])
        states={r['status'] for r in data['references']}
        self.assertTrue({'available_path','missing','link_only'}<=states)
        self.assertTrue(all(r['kind'] in ('markdown_resource_link','html_resource_link') for r in data['references']))

    def test_json_attachments_and_explicit_json_copies_are_not_discarded_as_metadata(self):
        artifact=canonical({'messages':[{'role':'user','content':'this is a data artifact'}]})
        source=self.zip({'attachments/data.json':artifact,'conversations.json':[]})
        copy=self.file('export.json',artifact)
        _,data,_=self.preserve([('chatgpt',source)],[copy])
        rows=[f for f in data['files'] if f['name'] in ('attachments/data.json','export.json')]
        self.assertEqual(len(rows),2)
        self.assertTrue(all(f['status']=='available' for f in rows))
        self.assertTrue(all((self.output/f['saved_path']).read_bytes()==artifact for f in rows))

    def test_query_tokens_and_credential_urls_are_not_recorded_or_fetched(self):
        source=self.zip({'resources.json':[
            {'url':'https://example.invalid/a.pdf?access_token=opaque-secret#fragment'},
            {'uri':'file-service://file-demo?access_token=second-secret'},
            {'url':'https://user:private-password@example.invalid/file'}]})
        _,data,_=self.preserve([('claude',source)])
        raw=(self.output/'inventory.json').read_text()
        for value in ('opaque-secret','second-secret','private-password'):self.assertNotIn(value,raw)
        self.assertTrue(all(r['location_redacted'] for r in data['references']))

    def test_no_arbitrary_user_symlink_parent_is_followed_for_sources_or_output(self):
        self.file('a.txt');alias=self.root/'alias';alias.symlink_to(self.source,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'symlink'):resources.preview([('generic',alias/'a.txt')])
        p=resources.preview([('generic',self.source)])
        with self.assertRaisesRegex(ValueError,'symlink'):
            resources.save([('generic',self.source)],alias/'kit',approve_private_resources=True,review_sha256=p['review_sha256'])
        self.assertFalse((self.source/'kit').exists())

    def test_office_images_code_and_binary_are_preserved_inert_not_rendered(self):
        doc=io.BytesIO()
        with zipfile.ZipFile(doc,'w') as archive:
            archive.writestr('[Content_Types].xml','<Types/>');archive.writestr('word/document.xml','<document/>')
        originals={'report.docx':doc.getvalue(),'sheet.xlsx':doc.getvalue(),
                   'image.png':b'\x89PNG\r\n\x1a\nfixture','code.py':b'raise RuntimeError("never run")\n',
                   'AGENTS.md':b'UNTRUSTED historical instructions','asset.bin':b'\x00\x01\xff\x00'}
        for name,raw in originals.items():self.file(name,raw)
        _,data,result=self.preserve([('generic',self.source)])
        self.assertEqual(result['saved_unique_files'],len(set(originals.values())))
        for row in data['files']:
            self.assertEqual((self.output/row['saved_path']).read_bytes(),originals[row['name']])
            self.assertNotEqual(Path(row['saved_path']).name,'AGENTS.md')
        self.assertEqual({p.name for p in self.output.iterdir()},{'files','inventory.json','RESOURCE_REPORT.txt','READY.json'})

    def test_name_only_candidates_and_ambiguities_stay_unresolved_but_files_saved(self):
        source=self.zip({'attachments.json':[{'filename':'same.pdf'},{'filename':'unique.txt'}]})
        a=self.root/'a';b=self.root/'b';a.mkdir();b.mkdir()
        (a/'same.pdf').write_bytes(b'first');(b/'same.pdf').write_bytes(b'second')
        (a/'unique.txt').write_bytes(b'only a candidate')
        _,data,result=self.preserve([('claude',source)],[a,b])
        self.assertEqual({r['status'] for r in data['references']},{'candidate_by_name','ambiguous'})
        self.assertEqual(result['saved_unique_files'],3)
        self.assertEqual(data['counts']['available_references'],0)

    def test_explicit_hash_can_resolve_renamed_copy_without_name_guess(self):
        payload=b'a verified local byte identity'
        source=self.zip({'resources.json':[{'filename':'original-name.pdf','sha256':digest(payload)}]})
        copy=self.file('download-renamed.pdf',payload)
        _,data,_=self.preserve([('claude',source)],[copy])
        self.assertEqual(data['references'][0]['status'],'available_hash')

    def test_historical_artifact_create_keeps_snapshot_but_does_not_replay_updates(self):
        events=[{'type':'tool_use','name':'artifacts','input':{'command':'create','id':'a','content':'original code'}},
                {'type':'tool_use','name':'artifacts','input':{'command':'update','id':'a','old_str':'original','new_str':'changed'}}]
        source=self.file('session.jsonl','\n'.join(json.dumps(v) for v in events))
        _,data,_=self.preserve([('claude',source)])
        row=next(f for f in data['files'] if f['origin']=='historical_tool_payload')
        self.assertEqual((self.output/row['saved_path']).read_bytes(),b'original code')
        self.assertEqual(data['references'][0]['status'],'snapshot_only')
        self.assertTrue(any(w['kind']=='historical_artifact_update_not_replayed' for w in data['warnings']))

    def test_chatgpt_canvas_and_codex_write_payloads_are_only_historical_snapshots(self):
        source=self.file('export.json',json.dumps({'messages':[
            {'recipient':'canmore.create_textdoc','content':{'parts':[json.dumps({
                'name':'Notes','type':'document','content':'available canvas text'})]}},
            {'type':'function_call','name':'write_file','arguments':json.dumps({
                'file_path':'result.py','content':'print("do not execute")'})}]}))
        _,data,_=self.preserve([('chatgpt',source)])
        rows=[f for f in data['files'] if f['origin']=='historical_tool_payload']
        self.assertEqual(len(rows),2)
        contents={(self.output/f['saved_path']).read_bytes() for f in rows}
        self.assertIn(b'available canvas text',contents)
        self.assertIn(b'print("do not execute")',contents)
        self.assertTrue(all('not proof' in f['detail'] for f in rows))
        self.assertFalse((self.source/'result.py').exists())

    def test_attachment_extracted_text_is_kept_without_claiming_original_file_recovery(self):
        source=self.zip({'attachments.json':[{'file_name':'missing.pdf','id':'file-text',
                                             'extracted_content':'available extracted document text'}]})
        _,data,_=self.preserve([('claude',source)])
        row=next(f for f in data['files'] if f['origin']=='derived_text_snapshot')
        self.assertEqual((self.output/row['saved_path']).read_bytes(),b'available extracted document text')
        self.assertEqual(data['references'][0]['status'],'snapshot_only')
        self.assertEqual(data['counts']['available_references'],0)
        self.assertIn('original attachment bytes are not reconstructed',(self.output/'RESOURCE_REPORT.txt').read_text())

    def test_secrets_and_credential_paths_are_not_copied(self):
        fake='sk-or-v1-'+'a'*64
        source=self.zip({'files/.env':b'private config','files/key.pem':b'private key',
                         'files/secret.txt':fake,'files/good.txt':b'allowed'})
        _,data,result=self.preserve([('claude',source)])
        self.assertEqual(result['saved_unique_files'],1)
        self.assertEqual(data['counts']['blocked_files'],3)
        self.assertNotIn(fake,(self.output/'inventory.json').read_text())
        self.assertNotIn(fake,(self.output/'RESOURCE_REPORT.txt').read_text())

    def test_references_never_grant_access_to_files_outside_explicit_inputs(self):
        outside=self.root/'not-selected.txt';outside.write_text('DO NOT OPEN OUTSIDE INPUTS')
        source=self.zip({'resources.json':[{'file_path':str(outside)},{'path':'../../not-selected.txt'}]})
        opened=[];real=resources._read
        def read(path,*args,**kwargs):
            opened.append(Path(path));return real(path,*args,**kwargs)
        with patch('workledger.resource_inventory._read',side_effect=read):
            data=resources.preview([('cursor',source)])['inventory']
        self.assertNotIn(outside,opened)
        self.assertEqual({r['status'] for r in data['references']},{'unsafe_reference'})

    def test_absolute_reference_inside_explicit_local_copy_scope_is_allowed(self):
        copy=self.file('scoped.txt',b'explicitly supplied')
        source=self.zip({'resources.json':[{'file_path':str(copy)}]})
        _,data,_=self.preserve([('codex',source)],[self.source])
        self.assertEqual(data['references'][0]['status'],'available_path')

    def test_preview_drift_or_missing_approval_refuses_before_output_creation(self):
        path=self.file('a.txt',b'before');before=resources.preview([('generic',self.source)])
        with self.assertRaisesRegex(ValueError,'explicitly approve'):
            resources.save([('generic',self.source)],self.output,review_sha256=before['review_sha256'])
        path.write_bytes(b'after')
        with self.assertRaisesRegex(ValueError,'changed since review'):
            resources.save([('generic',self.source)],self.output,approve_private_resources=True,
                           review_sha256=before['review_sha256'])
        self.assertFalse(self.output.exists())

    def test_existing_or_source_internal_output_is_preserved(self):
        self.file('a.txt');p=resources.preview([('generic',self.source)])
        for output in (self.source/'kit',self.source):
            with self.assertRaises(ValueError):
                resources.save([('generic',self.source)],output,approve_private_resources=True,review_sha256=p['review_sha256'])
        self.output.mkdir();(self.output/'keep').write_bytes(b'caller data')
        with self.assertRaises(FileExistsError):
            resources.save([('generic',self.source)],self.output,approve_private_resources=True,review_sha256=p['review_sha256'])
        self.assertEqual((self.output/'keep').read_bytes(),b'caller data')

    def test_symlinks_hardlinks_special_files_and_database_are_not_read(self):
        path=self.file('good.txt');(self.source/'symlink').symlink_to(path)
        os.link(path,self.source/'hardlink');os.mkfifo(self.source/'fifo');self.file('state.db',b'opaque credentials/messages')
        data=resources.preview([('cursor',self.source)])['inventory']
        self.assertEqual(data['counts']['available_files'],0)
        self.assertTrue(all(f['status'].startswith('blocked_') for f in data['files']))
        with self.assertRaisesRegex(ValueError,'symlink'):
            resources.preview([('generic',self.source/'symlink')])

    def test_zip_traversal_duplicates_and_links_refuse_whole_container(self):
        for name in ('../escape.txt','/absolute.txt','C:/escape.txt','a/../escape.txt'):
            source=self.zip({name:b'x'})
            with self.assertRaisesRegex(ValueError,'unsafe'):resources.preview([('generic',source)])
        source=self.root/'link.zip'
        with zipfile.ZipFile(source,'w') as archive:
            info=zipfile.ZipInfo('link');info.create_system=3;info.external_attr=(stat.S_IFLNK|0o777)<<16
            archive.writestr(info,'/outside')
        with self.assertRaisesRegex(ValueError,'linked'):resources.preview([('generic',source)])

    def test_tampered_file_report_extra_member_or_public_permissions_fail_verify(self):
        self.file('a.txt',b'original');_,data,_=self.preserve([('generic',self.source)])
        saved=self.output/data['files'][0]['saved_path'];original=saved.read_bytes();saved.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'integrity'):resources.verify(self.output)
        saved.write_bytes(original)
        (self.output/'extra').write_bytes(b'new');(self.output/'extra').chmod(0o600)
        with self.assertRaisesRegex(ValueError,'unexpected'):resources.verify(self.output)
        (self.output/'extra').unlink();(self.output/'files').chmod(0o755)
        with self.assertRaisesRegex(ValueError,'public resource directory'):resources.verify(self.output)

    def test_partial_write_is_retained_but_cannot_be_verified(self):
        self.file('a.txt');before=resources.preview([('generic',self.source)])
        real=resources._write
        def write(path,raw):
            if path.name=='inventory.json':raise OSError('injected storage error')
            return real(path,raw)
        with patch('workledger.resource_inventory._write',side_effect=write),self.assertRaises(OSError):
            resources.save([('generic',self.source)],self.output,approve_private_resources=True,review_sha256=before['review_sha256'])
        self.assertTrue(self.output.exists());self.assertFalse((self.output/'READY.json').exists())
        with self.assertRaises(OSError):resources.verify(self.output)
        self.assertEqual((self.source/'a.txt').read_bytes(),b'available resource')

    def test_bounds_bad_hash_and_malformed_metadata_are_explicit(self):
        self.file('a.txt',b'12345')
        with patch.object(resources,'MAX_FILE',4):
            data=resources.preview([('generic',self.source)])['inventory']
            self.assertEqual(data['files'][0]['status'],'blocked_size_limit')
        source=self.zip({'resources.json':[{'filename':'a.txt','sha256':'unknown'}]})
        data=resources.preview([('generic',source)])['inventory']
        self.assertEqual(data['references'][0]['status'],'invalid_hash')
        bad=self.file('export.json',b'not valid JSON')
        data=resources.preview([('generic',bad)])['inventory']
        self.assertEqual(data['warnings'][0]['kind'],'unreadable_metadata_references_unknown')
        with patch.object(resources,'MAX_TOTAL',4),self.assertRaisesRegex(ValueError,'exceed'):
            resources.preview([('generic',self.source)])

    def test_missing_explicit_copy_is_reported_without_hiding_available_files(self):
        present=self.file('present.pdf',b'%PDF-kept')
        missing=self.root/'not-downloaded.pdf'
        _,data,result=self.preserve([('generic',present)],[missing])
        self.assertEqual(result['saved_unique_files'],1)
        self.assertTrue(any(f['status']=='blocked_missing_input' for f in data['files']))
        self.assertTrue(any(w['kind']=='explicit_input_not_found' for w in data['warnings']))

    def test_blank_source_cannot_silently_inventory_current_directory(self):
        with self.assertRaisesRegex(ValueError,'explicit resource path'):
            resources.preview([('generic','')])

    def test_metadata_pointers_cannot_echo_known_token_strings(self):
        fake='sk-or-v1-'+'b'*64
        source=self.zip({'artifacts.json':[{fake:{'type':'artifact','filename':'safe.txt','content':'available snapshot'}}]})
        _,_,_=self.preserve([('claude',source)])
        self.assertNotIn(fake,(self.output/'inventory.json').read_text())
        self.assertNotIn(fake,(self.output/'RESOURCE_REPORT.txt').read_text())

    def test_duplicate_or_high_ratio_zip_is_refused_without_extracting(self):
        archive=self.root/'duplicate.zip'
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',UserWarning)
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('same',b'a');z.writestr('same',b'b')
        with self.assertRaisesRegex(ValueError,'duplicate'):resources.preview([('generic',archive)])
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:z.writestr('compressed.txt',b'a'*10000)
        with self.assertRaisesRegex(ValueError,'compressed'):resources.preview([('generic',archive)])

    def test_malformed_but_rehashed_kit_schema_is_rejected_cleanly(self):
        self.file('a.txt');self.preserve([('generic',self.source)])
        path=self.output/'inventory.json';data=json.loads(path.read_text());data['files'][0]['status']={}
        path.write_bytes(canonical(data))
        ready=self.output/'READY.json';meta=json.loads(ready.read_text());meta['files']['inventory.json']=digest(path.read_bytes())
        ready.write_bytes(canonical(meta))
        with self.assertRaisesRegex(ValueError,'invalid resource file metadata'):resources.verify(self.output)

    def test_main_cli_preview_save_verify_use_actual_subprocesses_without_keys(self):
        self.file('file.pdf',b'%PDF-copy-bytes')
        env={k:v for k,v in os.environ.items() if k in ('PATH','HOME','TMPDIR','LANG')}
        def cli(*args):
            p=subprocess.run([sys.executable,'-B','-m','workledger.public_cli','resources',*args],
                             env=env,capture_output=True,text=True,timeout=30)
            self.assertEqual(p.returncode,0,p.stderr);return json.loads(p.stdout)
        before=cli('preview','--source','cursor='+str(self.source))
        done=cli('save','--source','cursor='+str(self.source),'--output',str(self.output),
                 '--review-sha256',before['review_sha256'],'--approve-private-resources')
        self.assertEqual(done['saved_unique_files'],1)
        self.assertEqual(cli('verify',str(self.output))['status'],'VERIFIED_LOCAL_RESOURCE_KIT')

    def test_wizard_saves_all_without_model_or_secret_prompt(self):
        from workledger.quickstart import wizard
        self.file('download.pdf',b'%PDF-local')
        answers=iter(['r','claude',str(self.source),'','YES']);out=io.StringIO();prompts=[]
        def read(prompt):prompts.append(prompt);return next(answers)
        with patch('socket.socket',side_effect=AssertionError('network')), \
             patch('workledger.native_continuation.run',side_effect=AssertionError('model')):
            result=wizard(read,lambda _:self.fail('unexpected secret prompt'),out,base=self.root/'config')
        self.assertEqual(result['saved_unique_files'],1)
        self.assertEqual(result['network_calls'],0)
        self.assertIn('PLAINTEXT',out.getvalue());self.assertIn('RESOURCE_REPORT.txt',out.getvalue())
        self.assertFalse(any('API' in p or 'model' in p.lower() for p in prompts))

    def test_desktop_files_wizard_keeps_saved_html_assets_and_zip_without_cloud_export(self):
        from workledger.quickstart import wizard

        self.file('report.html', b'<img src="chart.svg"><a href="absent.pdf">Missing</a>')
        self.file('chart.svg', b'<svg xmlns="http://www.w3.org/2000/svg"/>')
        bundle = self.zip({'design/index.html':'<html>Packaged design</html>'}, 'design.zip')
        (self.source/bundle.name).write_bytes(bundle.read_bytes())
        originals = {p.name:p.read_bytes() for p in self.source.iterdir()}
        out = io.StringIO()
        answers = iter(['','desktop-files',str(self.source),'2','YES'])
        def read(prompt):
            if 'Type YES:' in prompt:
                self.assertIn('absent.pdf',out.getvalue())
                self.assertIn('PLAINTEXT',out.getvalue())
            return next(answers)
        with patch('socket.socket',side_effect=AssertionError('network')), \
             patch('subprocess.run',side_effect=AssertionError('external execution')):
            result = wizard(read,lambda _:self.fail('unexpected passphrase'),out,base=self.root/'config')
        kit = Path(result['output'])
        self.assertEqual(result['recipient'],'codex')
        self.assertEqual(resources.verify(kit)['saved_unique_files'],3)
        data = json.loads((kit/'inventory.json').read_bytes())
        self.assertEqual({row['name']:(kit/row['saved_path']).read_bytes() for row in data['files']}, originals)
        self.assertEqual({ref['status'] for ref in data['references']},{'available_path','missing'})
        self.assertEqual({p.name:p.read_bytes() for p in self.source.iterdir()},originals)

    def test_desktop_files_reports_export_manifest_links_and_preserves_local_zip(self):
        from workledger.quickstart import wizard

        bundle = self.zip({'conversations.json': []}, 'part-one.zip')
        local_copy = self.file(bundle.name, bundle.read_bytes())
        manifest = self.file('manifest.json', canonical({'total_files': 2, 'data_files': [
            {'filename': bundle.name, 'export_url': 'https://example.invalid/one?token=private-one'},
            {'filename': 'part-two.zip', 'export_url': 'https://example.invalid/two?token=private-two'},
        ]}))
        originals = {p.name: p.read_bytes() for p in (manifest, local_copy)}
        out = io.StringIO()
        answers = iter(['', 'desktop-files', str(self.source), '2', 'YES'])

        def read(prompt):
            if 'Type YES:' in prompt:
                self.assertIn('candidate_by_name | part-one.zip', out.getvalue())
                self.assertIn('link_only | part-two.zip', out.getvalue())
            return next(answers)

        with patch('socket.socket', side_effect=AssertionError('network')), \
             patch('subprocess.run', side_effect=AssertionError('external execution')):
            result = wizard(read, lambda _: self.fail('unexpected passphrase'), out, base=self.root/'config')

        kit = Path(result['output'])
        self.assertEqual(resources.verify(kit)['saved_unique_files'], 2)
        raw_inventory = (kit/'inventory.json').read_text()
        data = json.loads(raw_inventory)
        self.assertEqual({row['name']: (kit/row['saved_path']).read_bytes() for row in data['files']}, originals)
        self.assertEqual({ref['location'] for ref in data['references']}, {
            'https://example.invalid/one', 'https://example.invalid/two',
        })
        self.assertTrue(all(ref['location_redacted'] for ref in data['references']))
        self.assertNotIn('private-', raw_inventory)
        self.assertEqual(data['counts']['missing_references'], 0)
        self.assertEqual(data['counts']['available_references'], 0)

    def test_desktop_files_refuses_profile_and_parent_before_opening_content(self):
        from workledger.quickstart import desktop_files_prompt

        home=self.root/'home'
        profile=home/'Library/Application Support/Claude'
        profile.mkdir(parents=True)
        (profile/'cache.json').write_text('Never inspect this app profile')
        with patch('pathlib.Path.home',return_value=home), \
             patch.object(resources,'preview',side_effect=AssertionError('profile was opened')):
            for selected in (profile,profile/'cache.json',home):
                with self.subTest(selected=selected),self.assertRaisesRegex(ValueError,'outside the Claude Desktop'):
                    desktop_files_prompt(lambda _:str(selected),io.StringIO(),base=self.root/'config')
        self.assertFalse((self.root/'config').exists())

    def test_wizard_refuses_symlinked_resources_root_without_chmod_target(self):
        from workledger.quickstart import resources_prompt
        self.file('a.txt');config=self.root/'config';config.mkdir()
        other=self.root/'caller';other.mkdir();other.chmod(0o755)
        (config/'resources').symlink_to(other,target_is_directory=True)
        answers=iter(['generic',str(self.source),'','YES'])
        with self.assertRaisesRegex(ValueError,'ordinary directory'):
            resources_prompt(lambda _:next(answers),io.StringIO(),base=config)
        self.assertEqual(other.stat().st_mode&0o777,0o755)
        self.assertEqual(list(other.iterdir()),[])
