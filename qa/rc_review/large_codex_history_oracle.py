"""Independent JSONL -> fingerprints -> encrypted ZIP/history comparison.

No OWL imports, model calls, dialogue printing or raw-log copying. The approved
redaction rules are reproduced here so the comparison does not call the exporter.
"""
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import sqlite3
import struct
import subprocess
import zipfile


PATTERNS = [re.compile(p) for p in (
    r'\b(?:sk-[A-Za-z0-9_\-]{18,}|ghp_[A-Za-z0-9_\-]{15,}|gho_[A-Za-z0-9_\-]{15,}|ghu_[A-Za-z0-9_\-]{15,}|ghs_[A-Za-z0-9_\-]{15,}|ghr_[A-Za-z0-9_\-]{15,}|github_pat_[A-Za-z0-9_\-]{15,}|xox[baprs]-[A-Za-z0-9_\-]{15,}|AIza[A-Za-z0-9_\-]{20,})\b',
    r'\bAKIA[A-Z0-9]{16}\b',
    r'(?i)\b(Authorization:\s*Bearer\s+)[A-Za-z0-9._~+/=-]{12,}',
    r'(?im)^(\s*[A-Z_]*(?:PASSWORD|SECRET|TOKEN|API_KEY)\s*[:=]\s*)\S.{5,}$',
)]
sha = lambda data: hashlib.sha256(data).hexdigest()


def mask(text):
    count = 0
    for pattern in PATTERNS:
        def replace(m):
            nonlocal count
            count += 1
            return (m.group(1) if m.lastindex else '')+'[REDACTED]'
        text = pattern.sub(replace,text)
    return text,count


def signatures(messages):
    return [{'role':m['role'],'sha256':sha(m['content'].encode()),
             'utf8_bytes':len(m['content'].encode()),'characters':len(m['content'])} for m in messages]


def capture(project, selected=None):
    project=Path(project).resolve(); home=Path.home()/'.codex'
    if selected is not None:
        rows=[(item['source_path'],) for item in selected.values()]
    else:
        with sqlite3.connect((home/'state_5.sqlite').as_uri()+'?mode=ro&immutable=1',uri=True) as db:
            rows=db.execute('SELECT rollout_path FROM threads WHERE archived=0 AND '
                '(cwd=? OR substr(cwd,1,?)=?) ORDER BY id',
                (str(project),len(str(project))+1,str(project)+'/')).fetchall()
    expected={}
    for (value,) in rows:
        path=Path(value)
        assert path.is_relative_to(home/'sessions') and '..' not in path.parts
        assert not any(p.is_symlink() for p in (path,*path.parents))
        limit=path.stat().st_size; preferred=[];fallback=[];h=hashlib.sha256();used=0
        with path.open('rb') as stream:
            while used<limit:
                raw=stream.readline(min(4*1024*1024,limit-used)+1)
                assert raw and raw.endswith(b'\n') and used+len(raw)<=limit
                used+=len(raw);h.update(raw);row=json.loads(raw);p=row.get('payload',{})
                if row.get('type')=='session_meta':
                    assert Path(p['cwd']).resolve().is_relative_to(project)
                if not isinstance(p,dict):continue
                if row.get('type')=='response_item' and p.get('type')=='message':
                    if p.get('role') not in ('user','assistant') or p.get('recipient') not in (None,'all') or p.get('channel') not in (None,'final') or p.get('status') not in (None,'completed'):continue
                    content=p.get('content');text=(content if isinstance(content,str) else '\n'.join(
                        b['text'] for b in content if isinstance(b,dict) and
                        b.get('type') in ('input_text','output_text') and isinstance(b.get('text'),str) and b['text'].strip()) if isinstance(content,list) else '')
                    if text.strip():preferred.append({'role':p['role'],'content':text})
                elif row.get('type')=='event_msg' and p.get('type') in ('user_message','agent_message'):
                    role='user' if p['type']=='user_message' else 'assistant'
                    if role=='assistant' and p.get('phase') not in (None,'final_answer'):continue
                    if isinstance(p.get('message'),str) and p['message'].strip():fallback.append({'role':role,'content':p['message']})
        messages=preferred or fallback;redactions=0
        for message in messages:
            message['content'],number=mask(message['content']);redactions+=number
        identity=sha(('codex:'+str(path.resolve())).encode())[:20]
        expected[identity]={'source_path':str(path),'source_prefix_bytes':limit,'source_prefix_sha256':h.hexdigest(),
                            'messages':signatures(messages),'redactions':redactions}
    assert len(expected)==49, 'Expected the owner-selected 49 project sessions'
    return expected


def reconstruct(records):
    original=[];i=0
    while i<len(records):
        part=records[i];ext=part.get('extensions',{})
        if not ext:original.append({'role':part['role'],'content':part['content']});i+=1;continue
        f=ext['owl_fragment'];count=f['parts'];group=records[i:i+count]
        assert f['message']==len(original) and f['part']==0 and len(group)==count
        assert [p['extensions']['owl_fragment'] for p in group]==[
            {'message':len(original),'part':n,'parts':count} for n in range(count)]
        assert all(p['role']==part['role'] for p in group)
        original.append({'role':part['role'],'content':''.join(p['content'] for p in group)});i+=count
    return original


def assert_snapshot_bounds(before,observed,later):
    assert len(before)<=len(observed)<=len(later)
    assert observed[:len(before)]==before and later[:len(observed)]==observed


def check(migration,password,expected,project,source_commit=None):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    before_snapshots=expected
    after=capture(project,selected=expected)
    assert set(after)==set(expected)
    for key in expected:
        assert after[key]['messages'][:len(expected[key]['messages'])]==expected[key]['messages']
    exported_snapshots={}
    root=Path(migration);sealed,=(root/'projects/backups').glob('*.owlsealed')
    data=sealed.read_bytes();magic=b'OWLSEALED\x01';assert data.startswith(magic)
    width=struct.unpack('>I',data[len(magic):len(magic)+4])[0];assert 0<width<=4096
    end=len(magic)+4+width;header=json.loads(data[len(magic)+4:end])
    assert (header['cipher'],header['kdf'],header['n'],header['r'],header['p'])==('AES-256-GCM','scrypt',32768,8,1)
    key=Scrypt(salt=base64.b64decode(header['salt']),length=32,n=32768,r=8,p=1).derive(password.encode())
    plain=AESGCM(key).decrypt(base64.b64decode(header['nonce']),data[end:],data[:end])
    assert plain==(root/'continuation/source.owltransfer').read_bytes()
    with zipfile.ZipFile(io.BytesIO(plain)) as z:
        assert z.testzip() is None
        manifest=json.loads(z.read('manifest.json'));ready=json.loads(z.read('READY.json'))
        assert sha(z.read('manifest.json'))==ready['manifest_sha256']
        for name,wanted in ready['files'].items():assert sha(z.read(name))==wanted
        assert {s['id'] for s in manifest['sessions']}==set(expected)
        for s in manifest['sessions']:
            packed=z.read(s['path']);assert sha(packed)==s['sha256'] and s['agent']=='codex'
            with zipfile.ZipFile(io.BytesIO(packed)) as native:
                assert native.testzip() is None
                meta=json.loads(native.read('bundle-manifest.json'));assert meta['assets']==[]
                context=native.read(meta['context']['path']);assert sha(context)==meta['context']['sha256']
                actual=reconstruct(json.loads(context)['messages'])
                observed=signatures(actual);before=expected[s['id']]['messages'];later=after[s['id']]['messages']
                assert_snapshot_bounds(before,observed,later)
                exported_snapshots[s['id']]={**expected[s['id']], 'messages':observed, 'redactions':s['redactions']}
                assert len(actual)==s['messages']
                assert expected[s['id']]['redactions']<=s['redactions']<=after[s['id']]['redactions']
        project_data=z.read('project.owlproject');assert sha(project_data)==manifest['project_sha256']
    expected=exported_snapshots
    recipient=root/'projects/recipients/owl/claude/project'
    received=json.loads((recipient/'OWL_PROJECT_HISTORY.json').read_bytes())
    assert {s['portable_session_id']:signatures(s['messages']) for s in received['sessions']}=={
        k:v['messages'] for k,v in expected.items()}
    workspace=root/'continuation/run/workspace'
    context=json.loads((workspace/'OWL_HANDOFF_CONTEXT.json').read_bytes())
    assert {s['portable_session_id']:signatures(s['messages']) for s in context['history']}=={
        k:v['messages'] for k,v in expected.items()}
    lines=(workspace/'OWL_HANDOFF_HISTORY.md').read_text().splitlines()
    index=json.loads((workspace/'OWL_HANDOFF_INDEX.json').read_text());assert len(index['sessions'])==49
    for number,entry in enumerate(index['sessions'],1):
        section=lines[entry['start_line']-1:entry['end_line']]
        assert section[0]==f'## Imported session {number}'
        messages=[];chunks=[];role=None
        for line in section[1:]:
            if line.startswith('### Message '):
                if role:messages.append({'role':role,'content':''.join(chunks)})
                role=line.rsplit(': ',1)[1];chunks=[]
            elif line.startswith('"'):chunks.append(json.loads(line))
        if role:messages.append({'role':role,'content':''.join(chunks)})
        assert signatures(messages)==expected[entry['portable_session_id']]['messages']
    with zipfile.ZipFile(io.BytesIO(project_data)) as capsule:
        inventory=json.loads(capsule.read('manifest.json'));exact=0;source_exact=0
        for item in inventory['files']:
            name=item['path'];assert not Path(name).is_absolute() and '..' not in Path(name).parts
            original=capsule.read('files/'+name);assert sha(original)==item['sha256']
            source=Path(project)/name
            if source.is_file():
                data=source.read_bytes()
                if source_commit is not None:
                    assert re.fullmatch('[0-9a-f]{40}',source_commit)
                    blob=subprocess.run(['git','cat-file','blob',source_commit+':'+name],
                        cwd=project,capture_output=True)
                    if blob.returncode==0:data=blob.stdout
                assert data==original;source_exact+=1
            a=(recipient/name).read_bytes()
            assert a==original or (name=='CLAUDE.md' and a.startswith(original))
            b=(workspace/('OWL_ORIGINAL_AGENT_INSTRUCTIONS.md' if name=='CLAUDE.md' else name)).read_bytes()
            assert b==original or (name=='CLAUDE.md' and b.startswith(original));exact+=1
    for snapshot in before_snapshots.values():
        h=hashlib.sha256();remaining=snapshot['source_prefix_bytes']
        with Path(snapshot['source_path']).open('rb') as f:
            while remaining:
                block=f.read(min(1024*1024,remaining));assert block;h.update(block);remaining-=len(block)
        assert h.hexdigest()==snapshot['source_prefix_sha256']
    return {'status':'PASS_INDEPENDENT_FULL_VISIBLE_HISTORY','sessions':49,
        'sessions_without_visible_messages':sum(not s['messages'] for s in expected.values()),
        'concurrent_visible_appends_included':sum(len(expected[k]['messages'])-len(before_snapshots[k]['messages']) for k in expected),
        'snapshot_boundary':'All pre-transfer messages retained; exports are source-exact prefixes between pre/post captures',
        'original_visible_messages':sum(len(s['messages']) for s in expected.values()),
        'redacted_utf8_bytes':sum(m['utf8_bytes'] for s in expected.values() for m in s['messages']),
        'redactions':sum(s['redactions'] for s in expected.values()),
        'source_project_files_exact':source_exact,'archive_project_entries_exact':exact,
        'canonical_recipient_and_task_history_exact':True,'indexed_readable_history_exact':True,
        'native_source_prefixes_unchanged':True,'active_log_appends_allowed_after_snapshot':True,
        'omitted_nonpublic_records_or_blocks':sum(s['omitted_count'] for s in manifest['sessions']),
        'unexported_other_sessions':manifest['unexported_other_sessions'],
        'unexported_compressed_codex_sessions':manifest['unexported_compressed_codex_sessions'],
        'model_calls':0,'native_session_restoration':False,'owl_modules_imported':False}
