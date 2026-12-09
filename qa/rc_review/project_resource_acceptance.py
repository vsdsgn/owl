"""Clean installed wizard: encrypted history + explicitly linked resource bytes.

Synthetic schema-shaped inputs only. Independent oracle uses ZIP/JSON/SHA and
AES-GCM/Scrypt, never imports OWL. No accounts, corporate data or model calls.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import shlex
import struct
import subprocess
import sys
import zipfile

from resource_inventory_acceptance import check as resource_check


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def decrypt(path,password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    raw=path.read_bytes();magic=b'OWLSEALED\x01';assert raw.startswith(magic)
    width=struct.unpack('>I',raw[len(magic):len(magic)+4])[0];assert 0<width<=4096
    end=len(magic)+4+width;h=json.loads(raw[len(magic)+4:end])
    assert (h['cipher'],h['kdf'],h['n'],h['r'],h['p'])==('AES-256-GCM','scrypt',32768,8,1)
    key=Scrypt(salt=base64.b64decode(h['salt']),length=32,n=32768,r=8,p=1).derive(password.encode())
    return json.loads(AESGCM(key).decrypt(base64.b64decode(h['nonce']),raw[end:],raw[:end]))


def check(checkout,root,wheelhouse,expected_commit):
    baseline=resource_check(checkout,root,wheelhouse,expected_commit)
    inputs=root/'work/project-inputs';inputs.mkdir(mode=0o700)
    copied=inputs/'downloads';copied.mkdir(mode=0o700)
    pdf=b'%PDF synthetic exact original bytes';(copied/'report.pdf').write_bytes(pdf)
    (copied/'manual.pdf').write_bytes(b'name-only candidate, not a confirmed original')
    raw_chats=[{'uuid':'one','name':'Same conversation title','project_uuid':'p-one',
                'chat_messages':[{'sender':'human','text':'Criterion ONLY in project one history.',
                    'files':[{'file_path':'files/one.txt'},
                             {'filename':'report.pdf','sha256':hashlib.sha256(pdf).hexdigest()},
                             {'filename':'missing.docx'}]}]},
               {'uuid':'two','name':'Same conversation title','project_uuid':'p-two',
                'chat_messages':[{'sender':'assistant','text':'Different project two criterion.'}]}]
    artifact=[{'id':'snapshot','filename':'app.html','conversation_id':'two','content':'<h1>Historical only</h1>'},
              {'filename':'conflict.bin','conversation_id':'one','project_uuid':'p-two'},
              {'filename':'unknown.bin','conversation_id':'absent'}, {'filename':'manual.pdf'}]
    downloads=root/'work/home/Downloads';downloads.mkdir(mode=0o700)
    exported=downloads/'claude.zip'
    with zipfile.ZipFile(exported,'w') as z:
        z.writestr('conversations.json',json.dumps(raw_chats));z.writestr('artifacts.json',json.dumps(artifact))
        z.writestr('projects.json',json.dumps([{'uuid':'p-one','name':'Duplicate project name'},
                                             {'uuid':'p-two','name':'Duplicate project name'}]))
        z.writestr('files/one.txt',b'original project one file')
    originals={p.relative_to(inputs).as_posix():sha(p) for p in inputs.rglob('*') if p.is_file()}
    export_before=sha(exported)
    exported.chmod(0o444)
    for p in inputs.rglob('*'):p.chmod(0o555 if p.is_dir() else 0o444)
    inputs.chmod(0o555)
    env={'HOME':str(root/'work/home'),'TMPDIR':str(root/'work/tmp'),'PATH':'/usr/bin:/bin',
         'TERM':'xterm-256color','LC_CTYPE':'UTF-8','OWL_CONFIG_HOME':str(root/'work/config'),
         'PYTHONDONTWRITEBYTECODE':'1'}
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tests'))
    from qa_clean_migrate_continue import terminal
    password='Synthetic project resource verification phrase'
    steps=[('Choose:',''),('Source (Enter=auto','export'),('Claude export JSON/ZIP file',''),
           ('Personal export number','1'),
           ('Additional downloaded resources',str(copied)),('Recipient number:','1'),('Type YES:','YES'),
           ('New local OWL backup passphrase',password),('Repeat local backup passphrase',password)]
    code,text=terminal(root/'owl',env,root/'work',steps,timeout=120,transcript_path=root/'project-wizard.log')
    assert code==0 and 'Export transfer complete. No model was started' in text,text[-2200:]
    assert password not in text and 'Start a native model' not in text
    assert text.index('conflicting_scope')<text.index('Transfer ALL') and text.index('PLAINTEXT')<text.index('Transfer ALL')
    run,=(root/'work/config/transfers').iterdir();folder=run/'cloud/recipients/claude'
    archive=run/'cloud/all.owlcloudsealed';history=decrypt(archive,password)
    assert json.loads((folder/'OWL_CLOUD_CONTEXT.json').read_bytes())==history
    expected={c['uuid']:[{'role':{'human':'user','assistant':'assistant'}[m['sender']],'text':m['text']}
                         for m in c['chat_messages']] for c in raw_chats}
    assert {c['source_id']:c['messages'] for c in history['conversations']}==expected
    index=json.loads((folder/'OWL_RESOURCE_INDEX.json').read_bytes())
    inventory=json.loads((folder/'OWL_RESOURCES/inventory.json').read_bytes())
    assert index['account_completeness']=='unknown' and not index['native_session_restored']
    groups={p['project_key']:p for p in index['projects']};assert set(groups)=={'claude:p-one','claude:p-two'}
    assert len({p['context_path'] for p in groups.values()})==2
    for key,native in [('claude:p-one','one'),('claude:p-two','two')]:
        p=groups[key];scoped=json.loads((folder/p['context_path']).read_bytes())
        assert [c['source_id'] for c in scoped['conversations']]==[native]
        assert scoped['conversations'][0]['messages']==expected[native]
        assert (folder/Path(p['context_path']).parent/scoped['resource_index']).resolve()==folder/'OWL_RESOURCE_INDEX.json'
    files={f['file_id']:f for f in index['files']};originals_by_name={'files/one.txt':b'original project one file',
        'report.pdf':pdf,'manual.pdf':b'name-only candidate, not a confirmed original',
        'app.html':b'<h1>Historical only</h1>'}
    assert {f['original_name'] for f in files.values()}==set(originals_by_name)
    for row in files.values():
        path=folder/row['path'];assert path.read_bytes()==originals_by_name[row['original_name']]
        assert sha(path)==row['sha256'] and path.stat().st_mode&0o777==0o600
    assert {files[k]['original_name'] for k in groups['claude:p-one']['file_ids']}=={'files/one.txt','report.pdf'}
    assert {files[k]['original_name'] for k in groups['claude:p-two']['file_ids']}=={'app.html'}
    assert {files[k]['original_name'] for k in index['unassigned_file_ids']}=={'manual.pdf'}
    by_id={r['id']:r for r in inventory['references']}
    scope={by_id[r['reference_id']]['name']:r for r in index['references'] if by_id[r['reference_id']]['name']}
    assert scope['missing.docx']['scope_status']=='linked' and scope['missing.docx']['resource_status']=='missing'
    assert scope['conflict.bin']['scope_status']=='conflicting_scope' and not scope['conflict.bin']['file_ids']
    assert scope['unknown.bin']['scope_status']=='unknown_scope' and not scope['unknown.bin']['file_ids']
    assert scope['manual.pdf']['scope_status']=='unassigned' and scope['manual.pdf']['resource_status']=='candidate_by_name'
    assert 'OWL_RESOURCE_INDEX' in (folder/'CLAUDE.md').read_text()
    report=(run/'MIGRATION_REPORT.txt').read_text();assert all(v in report for v in ('missing.docx','unknown_scope','conflicting_scope','PLAINTEXT'))
    assert not (run/'continuation').exists()
    # Actual installed CLI authentication of the final archive+recipient tree.
    command=root/'verify-cloud';command.write_text('#!/bin/sh\nexec '+shlex.quote(str(root/'owl'))+' cloud verify-local '+
        shlex.quote(str(archive))+' --destination '+shlex.quote(str(run/'cloud/recipients'))+'\n');command.chmod(0o700)
    code,text=terminal(command,env,root/'work',[('OWL backup passphrase (hidden)',password)],timeout=90,transcript_path=root/'project-verify.log')
    assert code==0 and 'VERIFIED_CLOUD_TO_LOCAL_MULTI_AGENT_HANDOFF' in text,text[-1200:]
    assert password not in text
    assert originals=={p.relative_to(inputs).as_posix():sha(p) for p in inputs.rglob('*') if p.is_file()}
    assert sha(exported)==export_before
    result={'status':'PASS_INSTALLED_PROJECT_RESOURCE_WIZARD','source_commit':expected_commit,
            'runtime':baseline['runtime'],'matching_python_modules':baseline['matching_python_modules'],
            'standalone_resource_acceptance':baseline['status'],'synthetic_inputs_only':True,
            'independent_oracle':{'product_modules_imported':False,'decrypted_history_matches_source':True,
                'project_scoped_histories':2,'original_file_rows_byte_compared':3,'historical_snapshots':1,
                'duplicate_titles_not_used_for_association':True,'missing_conflicting_unknown_unassigned_checked':True},
            'installed_verify_local_cli_passed':True,'originals_unchanged':True,
            'wizard_download_detection_and_selection':True,
            'sandbox_denials':baseline['sandbox_denials'],'api_keys_inherited':False,'model_calls':0,
            'hosted_ci_started':False,'native_account_or_session_restored':False,
            'real_vendor_schema_or_corporate_acceptance':False,'independent_human_usability':'NOT_RUN'}
    (root/'project-result.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('checkout','root','wheelhouse'):parser.add_argument('--'+name,type=Path,required=True)
    parser.add_argument('--expected-commit',required=True);args=parser.parse_args()
    print(json.dumps(check(args.checkout.resolve(),args.root.resolve(),args.wheelhouse.resolve(),args.expected_commit)))
