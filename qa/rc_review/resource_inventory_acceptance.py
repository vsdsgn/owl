"""Installed CLI/PTY resource acceptance on synthetic provider-shaped inputs only.

No accounts, customer exports, model calls or network beyond optional installer
package downloads. Post-install execution is OS-sandboxed. The oracle uses only
JSON/ZIP/SHA and original fixture bytes, never the product's verifier internals.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import zipfile

from mac_owner_setup import profile


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture(root):
    inputs=root/'work/inputs';inputs.mkdir(parents=True)
    def zipped(name,entries):
        path=inputs/name
        with zipfile.ZipFile(path,'w') as z:
            for key,value in entries.items():z.writestr(key,json.dumps(value) if isinstance(value,(dict,list)) else value)
        return path
    pdf=b'%PDF-1.4\nSynthetic resource bytes, not a rendered-document acceptance\n'
    claude=zipped('claude.zip',{'artifacts.json':[
        {'id':'remote','title':'Hosted artifact','url':'https://example.invalid/artifact?access_token=private-query'},
        {'id':'snapshot','filename':'demo.html','content':'<h1>Historical synthetic artifact</h1>'},
        {'file_path':'files/report.pdf','sha256':hashlib.sha256(pdf).hexdigest()},
        {'filename':'same.pdf'},{'file_path':'files/missing.pdf'},
        {'file_name':'old.pdf','extracted_content':'Only extracted text is available'}],
        'files/report.pdf':pdf,'files/.env':b'NOT COPIED','files/credential.txt':'sk-or-v1-'+'x'*64})
    chatgpt=zipped('chatgpt.zip',{'conversations.json':[{'mapping':{'one':{'message':{
        'content':{'parts':[{'asset_pointer':'file-service://file-demo'}]}}}}}],
        'file-demo-image.png':b'\x89PNG\r\nsynthetic image byte fixture'})
    codex=inputs/'codex';codex.mkdir();(codex/'output.py').write_text('print("local file, never run")\n')
    (codex/'session.jsonl').write_text(json.dumps({'type':'function_call','name':'read_file',
        'arguments':json.dumps({'file_path':'output.py'})})+'\n')
    cursor=inputs/'cursor';(cursor/'assets').mkdir(parents=True);(cursor/'chats').mkdir()
    (cursor/'assets/diagram.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    (cursor/'chats/export.md').write_text('![diagram](../assets/diagram.svg)\n[missing](../assets/lost.svg)\n')
    (cursor/'state.vscdb').write_bytes(b'unsupported native database, never decoded/copied')
    gemini=inputs/'gemini.json'
    gemini.write_text(json.dumps({'messages':[{'parts':[{'fileData':{
        'fileUri':'https://example.invalid/gemini.pdf?signature=private-query'}}]}]}))
    downloads=inputs/'downloads';(downloads/'one').mkdir(parents=True);(downloads/'two').mkdir()
    (downloads/'one/same.pdf').write_bytes(b'%PDF first local candidate')
    (downloads/'two/same.pdf').write_bytes(b'%PDF second local candidate')
    document=downloads/'saved.docx'
    with zipfile.ZipFile(document,'w') as z:
        z.writestr('[Content_Types].xml','<Types/>');z.writestr('word/document.xml','<document/>')
    protected=root/'protected.txt';protected.write_text('OUTSIDE INPUT SCOPE: do not include')
    # A declared path outside inputs must never grant permission to open it.
    with zipfile.ZipFile(claude,'a') as z:z.writestr('resources.json',json.dumps([{'file_path':str(protected)}]))
    return [('claude',claude),('gpt',chatgpt),('codex',codex),('cursor',cursor),('gemini',gemini)],[downloads],protected


def hashes(root):return {str(p.relative_to(root)):sha(p) for p in root.rglob('*') if p.is_file()}


def oracle(kit, sources, copies):
    ready=json.loads((kit/'READY.json').read_bytes());data=json.loads((kit/'inventory.json').read_bytes())
    assert ready['schema']=='owl-resource-kit-1' and data['schema']=='owl-resource-inventory-1'
    assert data['network_calls']==0 and not data['native_session_restored'] and data['account_completeness']=='unknown'
    actual={p.relative_to(kit).as_posix() for p in kit.rglob('*') if p.is_file()}
    assert actual==set(ready['files'])|{'READY.json'}
    for name,wanted in ready['files'].items():
        assert not name.startswith('/') and '..' not in Path(name).parts
        assert sha(kit/name)==wanted
        assert (kit/name).stat().st_mode&0o777==0o600
    source_by_id={s['id']:s for s in data['sources']};saved=0;seen=set();actual_file_bytes=0;snapshots=0
    for row in data['files']:
        if row['status']!='available':assert 'saved_path' not in row;continue
        path=row['saved_path'];assert path.startswith('files/') and '..' not in Path(path).parts
        raw=(kit/path).read_bytes();assert len(raw)==row['size'] and hashlib.sha256(raw).hexdigest()==row['sha256']
        if row['origin'] in ('local_file','local_copy','export_member'):
            source=source_by_id[row['source']];original=Path(source['path'])
            if row['origin']=='export_member':
                with zipfile.ZipFile(original) as z:expected=z.read(row['name'])
            else:expected=(original/row['name'] if source['is_directory'] else original).read_bytes()
            assert raw==expected;actual_file_bytes+=1
        else:
            assert row['origin'] in ('inline_artifact_snapshot','derived_text_snapshot','historical_tool_payload','historical_patch_payload')
            assert raw in (b'<h1>Historical synthetic artifact</h1>',b'Only extracted text is available')
            snapshots+=1
        seen.add(path);saved+=1
    states={r['status'] for r in data['references']}
    assert {'available_hash','available_id','available_path','ambiguous','missing','link_only','snapshot_only','unsafe_reference'}<=states
    assert data['counts']['blocked_files']>=3 and data['counts']['unresolved_references']>0
    report=(kit/'RESOURCE_REPORT.txt').read_text();assert 'Account completeness: UNKNOWN' in report
    assert all(word in report for word in ('ambiguous','missing','link_only','snapshot_only'))
    assert 'private-query' not in (kit/'inventory.json').read_text()
    assert b'OUTSIDE INPUT SCOPE' not in b''.join((kit/p).read_bytes() for p in seen)
    assert len(seen)==len(set(f['saved_path'] for f in data['files'] if f['status']=='available'))
    return {'status':'PASS_INDEPENDENT_RESOURCE_ORACLE','available_rows':saved,'unique_saved_files':len(seen),
            'original_file_rows_compared_byte_for_byte':actual_file_bytes,'historical_or_derived_snapshots':snapshots,
            'required_missing_association_states_present':True,'blocked_files_not_saved':True,
            'product_verifier_imported':False}


def check(checkout, root, wheelhouse, expected_commit):
    if sys.platform!='darwin' or root.exists():raise ValueError('new Mac verifier directory required')
    actual=subprocess.check_output(['git','-C',str(checkout),'rev-parse','HEAD'],text=True).strip()
    if actual!=expected_commit:raise ValueError('unexpected public source commit')
    os.umask(0o077);(root/'work/home').mkdir(parents=True);(root/'work/tmp').mkdir()
    sources,copies,protected=fixture(root)
    inputs=root/'work/inputs';before=hashes(inputs)
    for p in inputs.rglob('*'):p.chmod(0o555 if p.is_dir() else 0o444)
    inputs.chmod(0o555)
    env={'HOME':str(root/'work/home'),'TMPDIR':str(root/'work/tmp'),'PATH':'/usr/bin:/bin',
         'TERM':'xterm-256color','LC_CTYPE':'UTF-8','OWL_CONFIG_HOME':str(root/'work/config'),
         'PIP_CONFIG_FILE':'/dev/null','PIP_NO_INDEX':'1','PIP_DISABLE_PIP_VERSION_CHECK':'1',
         'OWL_PYTHON':str(Path(sys._base_executable).resolve()),'OWL_WHEELHOUSE':str(wheelhouse),
         'PYTHONDONTWRITEBYTECODE':'1'}
    with (root/'install.log').open('w') as log:
        subprocess.run(['/bin/sh',str(checkout/'install.sh')],env=env,cwd=root/'work',stdout=log,stderr=log,check=True,timeout=180)
    python=root/'work/home/.local/share/owl/venv/bin/python'
    lib=Path(subprocess.check_output([str(python),'-I','-c','import sysconfig;print(sysconfig.get_path("purelib"))'],env=env,text=True).strip())
    modules=list((checkout/'workledger').glob('*.py'))
    assert all(p.read_bytes()==(lib/'workledger'/p.name).read_bytes() for p in modules)
    # Anchored O_NOFOLLOW directory opens need parent directory handles. Literal
    # rules grant those handles, not descendant file contents; the outside-file
    # denial probe below must still pass.
    parents='(allow file-read* '+ ' '.join('(literal '+json.dumps(str(p))+')' for p in root.parents)+')\n'
    policy=root/'sandbox.sb';policy.write_text(profile(root,Path(sys._base_executable).resolve(),Path(sys.base_prefix).resolve())+
                                              parents+'(deny file-read* (literal '+json.dumps(str(protected))+'))\n')
    entry=root/'owl';entry.write_text('#!/bin/sh\nexec /usr/bin/sandbox-exec -f '+shlex.quote(str(policy))+' '+
        shlex.quote(str(python))+' -I -B -m workledger.public_cli "$@"\n');entry.chmod(0o700)
    probe='''import errno,json,socket,subprocess
result={}
for name,action in [('network',lambda:socket.socket().connect(('127.0.0.1',9))),
 ('external_exec',lambda:subprocess.run(['/usr/bin/true'],check=True)),
 ('outside_read',lambda:open('''+repr(str(protected))+''').read())]:
 try:action();result[name]=False
 except OSError as e:result[name]=e.errno in (errno.EPERM,errno.EACCES)
assert all(result.values()),result
print(json.dumps(result))'''
    probes=json.loads(subprocess.check_output(['/usr/bin/sandbox-exec','-f',str(policy),str(python),'-I','-B','-c',probe],env=env,text=True,cwd=root/'work'))
    args=[]
    for provider,path in sources:args.extend(['--source',provider+'='+str(path)])
    for path in copies:args.extend(['--local-copy',str(path)])
    def cli(*args):return subprocess.run([str(entry),*args],env=env,cwd=root/'work',capture_output=True,text=True,timeout=90)
    p=cli('resources','preview',*args);assert p.returncode==0,p.stderr
    (root/'preview.json').write_text(p.stdout);preview=json.loads(p.stdout)
    kit=root/'work/cli-kit'
    p=cli('resources','save',*args,'--output',str(kit),'--approve-private-resources','--review-sha256',preview['review_sha256'])
    assert p.returncode==0,p.stderr
    (root/'save.json').write_text(p.stdout)
    checked=cli('resources','verify',str(kit));assert checked.returncode==0,checked.stderr
    independent=oracle(kit,sources,copies)
    # Genuine terminal entry through main wizard, one export + explicit local copies.
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tests'))
    from qa_clean_migrate_continue import terminal
    steps=[('Choose:','r'),('Resource provider','claude'),('Resource export ZIP/JSON/JSONL',str(sources[0][1])),
           ('Additional downloaded files',str(copies[0])),('Type YES:','YES')]
    code,text=terminal(entry,env,root/'work',steps,timeout=90,transcript_path=root/'resource-wizard.log')
    assert code==0 and 'RESOURCE_REPORT.txt' in text and 'PLAINTEXT' in text,text[-1200:]
    assert text.index('ambiguous')<text.index('Save ALL available resource')
    assert 'API key:' not in text and 'Start a native model' not in text and 'private-query' not in text
    wizard_kit,=(root/'work/config/resources').iterdir()
    assert cli('resources','verify',str(wizard_kit)).returncode==0
    sample=next((kit/'files').iterdir());original=sample.read_bytes();sample.write_bytes(original+b'changed')
    tampered=cli('resources','verify',str(kit));assert tampered.returncode==2
    sample.write_bytes(original);assert cli('resources','verify',str(kit)).returncode==0
    assert before==hashes(inputs)
    desktop=root/'work/desktop-output';desktop.mkdir(mode=0o700)
    (desktop/'artifact.html').write_text('<img src="chart.svg"><a href="missing.pdf">Missing</a>')
    (desktop/'chart.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"/>')
    with zipfile.ZipFile(desktop/'design.zip','w') as bundle:
        bundle.writestr('index.html','<html>Packaged synthetic design</html>')
    desktop_before=hashes(desktop)
    for original in desktop.iterdir():original.chmod(0o400)
    desktop.chmod(0o500)
    steps=[('Choose:',''),('Source (Enter=auto','desktop-files'),
           ('Saved Claude Desktop artifact',str(desktop)),('Recipient number:','2'),('Type YES:','YES')]
    code,text=terminal(entry,env,root/'work',steps,timeout=90,transcript_path=root/'desktop-files-wizard.log')
    assert code==0 and 'Use inventory.json' in text and 'missing.pdf' in text
    assert text.index('missing.pdf') < text.index('Type YES:')
    kits=root/'work/config/resources'
    desktop_kit,=(p for p in kits.iterdir() if p!=wizard_kit)
    assert desktop_kit.name.endswith('-codex') and cli('resources','verify',str(desktop_kit)).returncode==0
    inventory=json.loads((desktop_kit/'inventory.json').read_bytes())
    assert {r['status'] for r in inventory['references']}=={'available_path','missing'}
    assert {r['name'] for r in inventory['files']}==set(desktop_before)
    for row in inventory['files']:
        saved=desktop_kit/row['saved_path']
        assert saved.read_bytes()==(desktop/row['name']).read_bytes()
        assert saved.stat().st_mode&0o777==0o600
    assert hashes(desktop)==desktop_before
    result={'status':'PASS_INSTALLED_RESOURCE_CLI_AND_WIZARD','source_commit':actual,
            'runtime':{'platform':sys.platform,'python':sys.version.split()[0]},'matching_python_modules':len(modules),
            'input_scope':'synthetic provider-shaped exports/local files only; no native client/corporate data acceptance',
            'provider_labels':['claude','chatgpt','codex','cursor','gemini','generic'],
            'cli_oracle':independent,'wizard_verified':True,'sandbox_denials':probes,
            'tamper_refused':True,'original_inputs_unchanged':True,'api_keys_inherited':False,
            'desktop_files_wizard':{'status':'PASS','synthetic_inputs_only':True,'exact_files':len(desktop_before),
                                    'missing_reference_reviewed':True,'preexisting_zip_preserved_as_file':True},
            'model_calls':0,'hosted_ci_started':False,'native_session_or_account_restored':False,
            'independent_human_usability':'NOT_RUN'}
    (root/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ('checkout','root','wheelhouse'):cli.add_argument('--'+name,type=Path,required=True)
    cli.add_argument('--expected-commit',required=True);args=cli.parse_args()
    print(json.dumps(check(args.checkout.resolve(),args.root.resolve(),args.wheelhouse.resolve(),args.expected_commit)))
