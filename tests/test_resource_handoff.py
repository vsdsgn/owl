"""Explicit scope, real encrypted handoff bytes and offline wizard regressions.

All inputs synthetic; these tests do not certify vendor exports or native resume.
"""
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from workledger import cloud_exports as cloud, resource_inventory as resources
from workledger.resource_handoff import project_index, preview
from workledger.portable import canonical, digest

PASSWORD='isolated synthetic resource handoff password'


class ResourceHandoffTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='owl-project-resources-')
        self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name).resolve()
        self.export=self.root/'claude.zip';self.copies=self.root/'downloads';self.copies.mkdir()
        self.pdf=b'%PDF synthetic available original'
        (self.copies/'report.pdf').write_bytes(self.pdf)
        (self.copies/'unrelated.pdf').write_bytes(b'unassigned, never inferred by title')
        self.write_export()
        self.sources=[('claude',self.export)];self.kit=self.root/'kit'

    def write_export(self):
        conversations=[{'uuid':'chat-one','name':'Duplicate title','project_uuid':'project-one',
            'chat_messages':[{'sender':'human','text':'Keep the history-only acceptance criterion.',
                'files':[{'file_path':'files/image.png'},
                         {'filename':'report.pdf','sha256':digest(self.pdf)},
                         {'filename':'missing.docx'}]}]},
            {'uuid':'chat-two','name':'Duplicate title','project_uuid':'project-two',
             'chat_messages':[{'sender':'assistant','text':'Second project history'}]},
            {'uuid':'ungrouped','name':'Duplicate title','chat_messages':[{'sender':'human','text':'Ungrouped history'}]}]
        artifacts=[{'id':'inline-one','filename':'saved.html','conversation_uuid':'chat-one',
                     'content':'<h1>Historical version only</h1>'},
                   {'filename':'conflict.pdf','project_uuid':'project-two','conversation_uuid':'chat-one'},
                   {'filename':'unknown.pdf','conversation_uuid':'unknown-chat'},
                   {'filename':'report.pdf'},
                   {'file_path':'files/project-only.txt','project_uuid':'project-two'}]
        with zipfile.ZipFile(self.export,'w') as z:
            z.writestr('conversations.json',json.dumps(conversations))
            z.writestr('projects.json',json.dumps([{'uuid':'project-one','name':'Same project name'},
                                                  {'uuid':'project-two','name':'Same project name'}]))
            z.writestr('artifacts.json',json.dumps(artifacts))
            z.writestr('files/image.png',b'original image bytes')
            z.writestr('files/project-only.txt',b'direct project association')

    def plan(self):return preview(self.sources,[self.copies])

    def save(self):
        planned=self.plan()
        resources.save(self.sources,self.kit,copies=[self.copies],approve_private_resources=True,
                       review_sha256=planned['resources']['review_sha256'])
        return planned

    def test_scope_inheritance_does_not_leak_between_conversations(self):
        refs=self.plan()['resources']['inventory']['references']
        image=next(r for r in refs if r['location']=='files/image.png')
        self.assertEqual(image['scope'],{'project_ids':['project-one'],'conversation_ids':['chat-one']})
        unscoped=next(r for r in refs if r['name']=='report.pdf' and 'scope' not in r)
        self.assertNotIn('scope',unscoped)
        inline=next(r for r in refs if r['name']=='saved.html')
        self.assertEqual(inline['scope'],{'conversation_ids':['chat-one']})

    def test_explicit_project_and_chat_links_missing_and_unassigned(self):
        planned=self.plan();index=planned['index']
        groups={p['project_key']:p for p in index['projects']}
        self.assertEqual(set(groups),{'claude:project-one','claude:project-two'})
        self.assertNotEqual(groups['claude:project-one']['context_path'],groups['claude:project-two']['context_path'])
        self.assertEqual(groups['claude:project-one']['conversation_keys'],['claude:chat-one'])
        self.assertEqual(index['ungrouped_conversation_keys'],['claude:ungrouped'])
        statuses={r['scope_status'] for r in index['references']}
        self.assertTrue({'linked','conflicting_scope','unknown_scope','unassigned'}<=statuses)
        inv=planned['resources']['inventory'];files={f['id']:f for f in inv['files']}
        linked=groups['claude:project-one']['file_ids']
        self.assertEqual({files[k]['name'] for k in linked},{'files/image.png','report.pdf','saved.html'})
        self.assertIn('unrelated.pdf',{files[k]['name'] for k in index['unassigned_file_ids']})
        missing=next(r for r in inv['references'] if r['name']=='missing.docx')
        association=next(r for r in index['references'] if r['reference_id']==missing['id'])
        self.assertEqual((association['scope_status'],association['resource_status']),('linked','missing'))
        self.assertFalse(association['file_ids'])

    def test_unknown_project_and_nested_conflicts_do_not_fabricate_projects(self):
        with zipfile.ZipFile(self.export,'a') as z:
            z.writestr('resources.json',json.dumps({'project_uuid':'project-one',
                'files':[{'project_uuid':'project-two','filename':'report.pdf'},
                         {'project_uuid':'absent','filename':'report.pdf'}]}))
        planned=self.plan();index=planned['index'];refs=planned['resources']['inventory']['references']
        new=[r for r in index['references'] if next(v for v in refs if v['id']==r['reference_id'])['declared_in']=='resources.json']
        self.assertTrue(all(r['scope_status']=='conflicting_scope' for r in new))
        self.assertTrue(all(not r['file_ids'] and not r['project_key'] for r in new))
        self.assertEqual(len(index['projects']),2)

    def test_source_hash_binding_refuses_other_export_even_with_same_identifiers(self):
        planned=self.plan();context=cloud.normalize_sources(self.sources)
        context['source_exports'][0]['source_export_sha256']='0'*64
        with self.assertRaisesRegex(ValueError,'exports differ'):
            project_index(context,planned['resources']['inventory'])

    def test_chatgpt_mapping_and_project_file_declarations_retain_explicit_scope(self):
        source=self.root/'gpt.zip'
        with zipfile.ZipFile(source,'w') as z:
            z.writestr('conversations.json',json.dumps([{'conversation_id':'gpt-chat','current_node':'one',
                'mapping':{'one':{'parent':None,'message':{'author':{'role':'user'},'content':{'parts':['Text']},
                    'metadata':{'attachments':[{'asset_pointer':'file-service://file-one'}]}}}}}]))
            z.writestr('file-one-report.pdf',b'copied GPT bytes')
        index=preview([('chatgpt',source)])['index']
        ref,=index['references'];self.assertEqual(ref['conversation_key'],'chatgpt:gpt-chat')
        self.assertEqual(ref['scope_status'],'linked');self.assertTrue(ref['file_ids'])
        self.assertEqual(index['projects'],[])
        self.assertEqual(index['ungrouped_conversation_keys'],['chatgpt:gpt-chat'])

    def test_gemini_explicit_conversation_url_links_resource_without_project_inference(self):
        source=self.root/'MyActivity.json'
        source.write_text(json.dumps([{'header':'Gemini Apps','titleUrl':'https://gemini.google.com/app/c/chat123',
            'details':[{'name':'Request','value':'Synthetic request'},{'name':'Response','value':'Synthetic response'}],
            'parts':[{'fileData':{'fileUri':'https://example.invalid/file.pdf?token=private'}}]}]))
        plan=preview([('gemini',source)]);entry,=plan['index']['references']
        self.assertEqual(entry['conversation_key'],'gemini:chat123')
        self.assertEqual(entry['scope_status'],'linked');self.assertEqual(entry['resource_status'],'link_only')
        self.assertFalse(entry['file_ids']);self.assertEqual(plan['index']['projects'],[])
        reference,=plan['resources']['inventory']['references']
        self.assertEqual(reference['location'],'https://example.invalid/file.pdf')
        self.assertTrue(reference['location_redacted'])

    def test_known_chat_with_unknown_project_keeps_chat_link_without_fabricating_project(self):
        source=self.root/'gpt-project.zip'
        with zipfile.ZipFile(source,'w') as z:
            z.writestr('conversations.json',json.dumps([{'conversation_id':'chat','project_id':'unavailable',
                'current_node':'one','mapping':{'one':{'parent':None,'message':{'author':{'role':'user'},
                    'content':{'parts':['Text']},'metadata':{'attachments':[{'asset_pointer':'file-service://file-one'}]}}}}}]))
            z.writestr('file-one-report.pdf',b'available bytes')
        index=preview([('chatgpt',source)])['index'];entry,=index['references']
        self.assertEqual(entry['scope_status'],'linked_conversation_unknown_project')
        self.assertEqual(entry['conversation_key'],'chatgpt:chat');self.assertIsNone(entry['project_key'])
        self.assertTrue(entry['file_ids']);self.assertEqual(index['projects'],[])
        self.assertEqual(index['unknown_project_reference_ids'],[entry['reference_id']])

    def test_malformed_scope_refused_and_no_title_name_matching(self):
        planned=self.plan();context=cloud.normalize_sources(self.sources)
        inv=planned['resources']['inventory'];inv['references'][0]['scope']={'conversation_ids':'chat-one'}
        with self.assertRaisesRegex(ValueError,'identifiers'):project_index(context,inv)

    @unittest.skipUnless(importlib.util.find_spec('cryptography'),'secure extra required')
    def test_all_five_handoffs_copy_bytes_and_bind_scoped_history_and_instructions(self):
        self.save();sealed=self.root/'history.owlcloudsealed'
        cloud.collect(self.sources,sealed,PASSWORD,acknowledge_private_history=True)
        dest=self.root/'recipients';before=self.export.read_bytes()
        with patch('socket.socket',side_effect=AssertionError('network')), \
             patch('subprocess.run',side_effect=AssertionError('client')):
            cloud.prepare_local(sealed,['claude','codex','gemini','opencode','hermes'],dest,PASSWORD,
                acknowledge_multi_recipient_disclosure=True,resource_kit=self.kit)
            self.assertEqual(cloud.verify_prepared(sealed,dest,PASSWORD)['local_workspaces'],5)
        for target,entry in [('claude','CLAUDE.md'),('codex','AGENTS.md'),('gemini','GEMINI.md'),('opencode','AGENTS.md'),('hermes','AGENTS.md')]:
            folder=dest/target;index=json.loads((folder/'OWL_RESOURCE_INDEX.json').read_bytes())
            first=next(p for p in index['projects'] if p['project_key']=='claude:project-one')
            context=json.loads((folder/first['context_path']).read_bytes())
            self.assertEqual([c['key'] for c in context['conversations']],['claude:chat-one'])
            self.assertIn('history-only',json.dumps(context));self.assertNotIn('Second project history',json.dumps(context))
            self.assertIn('OWL_RESOURCE_INDEX', (folder/entry).read_text())
            files={f['file_id']:f for f in index['files']}
            for identity in first['file_ids']:
                path=folder/files[identity]['path'];self.assertEqual(digest(path.read_bytes()),files[identity]['sha256'])
                self.assertEqual(path.stat().st_mode&0o777,0o600)
            relative=Path(first['context_path']).parent/context['resource_index']
            self.assertEqual((folder/relative).resolve(),folder/'OWL_RESOURCE_INDEX.json')
        self.assertEqual(self.export.read_bytes(),before)

    @unittest.skipUnless(importlib.util.find_spec('cryptography'),'secure extra required')
    def test_index_context_instruction_resource_and_membership_tampering_refused(self):
        self.save();sealed=self.root/'history.owlcloudsealed'
        cloud.collect(self.sources,sealed,PASSWORD,acknowledge_private_history=True)
        dest=self.root/'recipients';cloud.prepare_local(sealed,['claude'],dest,PASSWORD,
            acknowledge_multi_recipient_disclosure=True,resource_kit=self.kit)
        folder=dest/'claude';index=json.loads((folder/'OWL_RESOURCE_INDEX.json').read_bytes())
        paths=['OWL_RESOURCE_INDEX.json','OWL_RESOURCE_INDEX.md','CLAUDE.md',
               index['projects'][0]['context_path'],index['files'][0]['path']]
        for name in paths:
            with self.subTest(name=name):
                path=folder/name;before=path.read_bytes();path.write_bytes(before+b'changed')
                with self.assertRaises(ValueError):cloud.verify_prepared(sealed,dest,PASSWORD)
                path.write_bytes(before)
        extra=folder/'projects/unexpected';extra.mkdir(mode=0o700)
        with self.assertRaisesRegex(ValueError,'unexpected'):cloud.verify_prepared(sealed,dest,PASSWORD)
        extra.rmdir();cloud.verify_prepared(sealed,dest,PASSWORD)
        for directory in (folder,folder/'projects',dest):
            directory.chmod(0o755)
            with self.assertRaisesRegex(ValueError,'private|unsafe'):cloud.verify_prepared(sealed,dest,PASSWORD)
            directory.chmod(0o700)
        cloud.verify_prepared(sealed,dest,PASSWORD)

    @unittest.skipUnless(importlib.util.find_spec('cryptography'),'secure extra required')
    def test_unrelated_kit_refused_before_any_recipient_created(self):
        self.save();sealed=self.root/'history.owlcloudsealed'
        with zipfile.ZipFile(self.export,'a') as z:z.writestr('new.txt','changed export')
        cloud.collect(self.sources,sealed,PASSWORD,acknowledge_private_history=True)
        with self.assertRaisesRegex(ValueError,'exports differ'):
            cloud.prepare_local(sealed,['claude'],self.root/'refused',PASSWORD,
                acknowledge_multi_recipient_disclosure=True,resource_kit=self.kit)
        self.assertFalse((self.root/'refused').exists())

    @unittest.skipUnless(importlib.util.find_spec('cryptography'),'secure extra required')
    def test_wizard_integrates_resources_once_and_records_unified_losses(self):
        from workledger.quickstart import wizard
        out=io.StringIO();answers=iter(['','export',str(self.export),str(self.copies),'1','YES']);prompts=[]
        def read(prompt):
            prompts.append(prompt)
            if 'Type YES:' in prompt:
                self.assertIn('PLAINTEXT',out.getvalue());self.assertIn('missing.docx',out.getvalue())
                self.assertIn('conflicting_scope',out.getvalue())
            return next(answers)
        with patch.dict(os.environ,{'HOME':str(self.root),'OWL_CONFIG_HOME':str(self.root/'config')},clear=True), \
             patch('socket.socket',side_effect=AssertionError('network')), \
             patch('workledger.native_continuation.run',side_effect=AssertionError('model')):
            result=wizard(read,lambda _:PASSWORD,out,base=self.root/'config')
        self.assertEqual(sum('Type YES:' in p for p in prompts),1)
        dest=Path(result['destination']);folder=dest/'cloud/recipients/claude'
        self.assertTrue((folder/'OWL_RESOURCE_INDEX.md').exists())
        text=Path(result['report']).read_text();self.assertIn('missing.docx',text)
        self.assertIn('conflicting_scope',text);self.assertIn('Resource copies are private PLAINTEXT',text)
        self.assertEqual(result['network_calls'],0);self.assertIsNone(result['continuation'])
        cloud.verify_prepared(dest/'cloud/all.owlcloudsealed',dest/'cloud/recipients',PASSWORD)

    @unittest.skipUnless(importlib.util.find_spec('cryptography'),'secure extra required')
    def test_wizard_decline_and_source_change_publish_nothing(self):
        from workledger.quickstart import run_unified_migration
        for change in (False,True):
            with self.subTest(change=change):
                config=self.root/('config-change' if change else 'config-no')
                answers=iter(['export',str(self.export),'','1','YES' if change else 'no'])
                def read(prompt):
                    if change and 'Type YES:' in prompt:
                        with zipfile.ZipFile(self.export,'a') as z:z.writestr('late.txt','changed after review')
                    return next(answers)
                with patch.dict(os.environ,{'HOME':str(self.root)},clear=True),self.assertRaisesRegex(ValueError,'changed since review|cancelled'):
                    run_unified_migration(read,lambda _:PASSWORD,io.StringIO(),base=config,offline_only=True)
                self.assertFalse(config.exists() and list((config/'transfers').iterdir()))

    @unittest.skipUnless(importlib.util.find_spec('cryptography'),'secure extra required')
    def test_system_path_alias_works_but_custom_link_publishes_nothing(self):
        self.save();sealed=self.root/'history.owlcloudsealed'
        cloud.collect(self.sources,sealed,PASSWORD,acknowledge_private_history=True)
        dest=self.root/'alias-recipients'
        alias=Path(str(dest).replace('/private/var/','/var/',1))
        cloud.prepare_local(sealed,['claude'],alias,PASSWORD,
            acknowledge_multi_recipient_disclosure=True,resource_kit=self.kit)
        self.assertEqual(cloud.verify_prepared(sealed,alias,PASSWORD)['local_workspaces'],1)
        parent=self.root/'real';parent.mkdir();link=self.root/'custom-link';link.symlink_to(parent,target_is_directory=True)
        with self.assertRaisesRegex(ValueError,'symlinked'):
            cloud.prepare_local(sealed,['claude'],link/'new-recipients',PASSWORD,
                acknowledge_multi_recipient_disclosure=True,resource_kit=self.kit)
        self.assertEqual(list(parent.iterdir()),[])

    @unittest.skipUnless(importlib.util.find_spec('cryptography'),'secure extra required')
    def test_main_cli_resource_option_and_verification_errors(self):
        from workledger.public_cli import main
        self.save();sealed=self.root/'history.owlcloudsealed'
        cloud.collect(self.sources,sealed,PASSWORD,acknowledge_private_history=True)
        dest=self.root/'cli-recipients'
        with patch('workledger.cloud_exports._read_secret',return_value=PASSWORD), \
             patch('sys.stdout',io.StringIO()),patch('sys.stderr',io.StringIO()):
            self.assertEqual(main(['cloud','prepare-local',str(sealed),'--to','claude',
                '--destination',str(dest),'--resource-kit',str(self.kit),
                '--acknowledge-multi-recipient-disclosure']),0)
            self.assertEqual(main(['cloud','verify-local',str(sealed),'--destination',str(dest)]),0)
            (dest/'claude/OWL_RESOURCE_INDEX.md').write_text('modified index')
            self.assertEqual(main(['cloud','verify-local',str(sealed),'--destination',str(dest)]),2)


if __name__=='__main__':unittest.main()
