"""Clean source install + actual PTY free wizard on retained genuine history.

No model execution or provider credentials. Network-independent installation uses
explicit dependency wheels. The second PTY run additionally has OS network/exec
denial. This is technical acceptance, not an unfamiliar-human usability claim.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import shlex
import subprocess
import sys
import struct
import tarfile
import zipfile

from mac_owner_setup import PRACTICE_SHA, rebind_database, profile
from verify_delivery import check as independent_check


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(checkout, root, practice, wheelhouse, expected_commit, *,
          online_install=False, source_provenance='authorized-github', claude_export=False):
    if sys.platform != 'darwin' or root.exists():
        raise ValueError('Use a new Mac acceptance directory')
    if sha(practice) != PRACTICE_SHA:
        raise ValueError('Unexpected retained practice archive')
    head = subprocess.check_output(['git','-C',str(checkout),'rev-parse','HEAD'],text=True).strip()
    if head != expected_commit or subprocess.check_output(
            ['git','-C',str(checkout),'status','--porcelain'],text=True).strip():
        raise ValueError('Expected clean exact GitHub checkout')
    if source_provenance == 'anonymous-github':
        origin=subprocess.check_output(['git','-C',str(checkout),'remote','get-url','origin'],text=True).strip()
        if origin != 'https://github.com/vsdsgn/owl.git':
            raise ValueError('Expected the standalone public OWL origin')
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tests'))
    from qa_clean_migrate_continue import terminal, hashes
    os.umask(0o077); root.mkdir(parents=True,mode=0o700)
    for directory in ('work/home','work/tmp','work/native/codex','work/native/gemini','work/native/hermes'):
        (root/directory).mkdir(parents=True)
    with tarfile.open(practice) as archive:
        for member in archive.getmembers():
            path=Path(member.name)
            allowed=(member.name.startswith('sources/OWL/') or
                     member.name=='source-profile/data/opencode/opencode.db')
            if member.isdir():
                if path.is_absolute() or '..' in path.parts:
                    raise ValueError('Unsafe fixture directory')
                continue
            if not member.isfile() or not allowed or path.is_absolute() or '..' in path.parts:
                raise ValueError('Unexpected practice file')
            destination=root/path;destination.parent.mkdir(parents=True,exist_ok=True)
            destination.write_bytes(archive.extractfile(member).read())
    db=root/'source-profile/data/opencode/opencode.db'
    original_fixture_db_sha=sha(db)
    rebind_database(db,root/'sources/OWL')
    source_before=hashes(root/'sources');db_before=sha(db)
    for path in (root/'sources').rglob('*'):
        path.chmod(0o555 if path.is_dir() else 0o444)
    (root/'sources').chmod(0o555);db.chmod(0o444)
    env={'HOME':str(root/'work/home'),'TMPDIR':str(root/'work/tmp'),
         'PATH':'/usr/bin:/bin','LC_CTYPE':'UTF-8','TERM':'xterm-256color',
         'OWL_CONFIG_HOME':str(root/'work/config'),
         'XDG_CONFIG_HOME':str(root/'work/home/.config'),
         'XDG_CACHE_HOME':str(root/'work/home/.cache'),
         'XDG_DATA_HOME':str(root/'source-profile/data'),
         'CODEX_HOME':str(root/'work/native/codex'),'GEMINI_CLI_HOME':str(root/'work/native/gemini'),
         'HERMES_HOME':str(root/'work/native/hermes'),'PYTHONDONTWRITEBYTECODE':'1',
         'PIP_NO_INDEX':'1','PIP_CONFIG_FILE':'/dev/null','PIP_DISABLE_PIP_VERSION_CHECK':'1',
         'OWL_PYTHON':str(Path(sys._base_executable).resolve()),'OWL_WHEELHOUSE':str(wheelhouse)}
    if online_install:
        env.pop('PIP_NO_INDEX');env.pop('OWL_WHEELHOUSE')
        env['PIP_NO_CACHE_DIR']='1';env['PIP_INDEX_URL']='https://pypi.org/simple'
    password='Isolated free workflow acceptance backup phrase'
    def steps(target):
        return [('Choose:',''),('Source (Enter=auto',''),('Detected project numbers',''),
                ('Recipient number:',str(target)),('Type YES:','YES'),
                ('New local OWL backup passphrase',password),
                ('Repeat local backup passphrase',password),('Task for later','')]
    install=root/'install-and-start'
    install.write_text('#!/bin/sh\nexec /bin/sh '+shlex.quote(str(checkout/'install.sh'))+' --start\n')
    install.chmod(0o700)
    code,text=terminal(install,env,root/'work',steps(1),timeout=240,
                       transcript_path=root/'install-start-pty.log')
    assert code==0 and 'No model was started' in text,text[-1500:]
    assert password not in text and 'Start a native model' not in text
    app=root/'work/home/.local/share/owl/venv';owl=app/'bin/owl';python=app/'bin/python'
    assert owl.is_file() and (root/'work/home/.local/bin/owl').resolve()==owl
    lib=Path(subprocess.check_output([str(python),'-I','-c',
        'import sysconfig;print(sysconfig.get_path("purelib"))'],env=env,text=True).strip())
    modules=list((checkout/'workledger').glob('*.py'))
    assert all(p.read_bytes()==(lib/'workledger'/p.name).read_bytes() for p in modules)
    # Permit only the base Python runtime under the same established Mac policy.
    policy=root/'sandbox.sb'
    # Resource copies use anchored directory handles; literal parents grant no
    # descendant file contents. Network and unrelated execution stay denied.
    parents='(allow file-read* '+ ' '.join('(literal '+json.dumps(str(p))+')' for p in root.parents)+')\n'
    policy.write_text(profile(root,Path(sys._base_executable).resolve(),Path(sys.base_prefix).resolve())+parents)
    sandbox=root/'sandbox-owl'
    sandbox.write_text('#!/bin/sh\nexec /usr/bin/sandbox-exec -f '+shlex.quote(str(policy))+
                       ' '+shlex.quote(str(python))+' -I -B -m workledger.public_cli "$@"\n')
    sandbox.chmod(0o700)
    probe='''import socket,subprocess,errno,json
result={}
for name,action in [('network',lambda:socket.socket().connect(('127.0.0.1',9))),
                    ('external_exec',lambda:subprocess.run(['/usr/bin/true'],check=True))]:
 try: action();result[name]=False
 except OSError as e: result[name]=e.errno in (errno.EPERM,errno.EACCES)
assert all(result.values()),result
print(json.dumps(result))'''
    probe_result=subprocess.check_output(['/usr/bin/sandbox-exec','-f',str(policy),str(python),
                                          '-I','-B','-c',probe],env=env,cwd=root/'work',text=True)
    code,text=terminal(sandbox,env,root/'work',steps(3),timeout=120,
                       transcript_path=root/'sandbox-free-pty.log')
    assert code==0 and 'No model was started' in text,text[-1500:]
    assert password not in text and 'Start a native model' not in text
    if claude_export:
        # A schema-shaped fixture, explicitly not a customer's actual account export.
        exported=root/'work/claude-synthetic.zip'
        with zipfile.ZipFile(exported,'w') as archive:
            archive.writestr('conversations.json',json.dumps([{
                'uuid':'synthetic-public-chat','name':'Synthetic transfer','project_uuid':'synthetic-project',
                'chat_messages':[{'sender':'human','text':'Retain these synthetic acceptance criteria.'},
                                 {'sender':'assistant','text':'Keep the checklist for later.'}]}]))
            archive.writestr('projects.json',json.dumps([{'uuid':'synthetic-project',
                                            'name':'Synthetic project','description':'Fixture only'}]))
        export_before=sha(exported)
        cloud_steps=[('Choose:',''),('Source (Enter=auto','export'),
                     ('Claude export JSON/ZIP file',str(exported)),
                     ('Additional downloaded resources',''),('Recipient number:','1'),
                     ('Type YES:','YES'),('New local OWL backup passphrase',password),
                     ('Repeat local backup passphrase',password)]
        code,text=terminal(sandbox,env,root/'work',cloud_steps,timeout=120,
                           transcript_path=root/'sandbox-claude-export-pty.log')
        assert code==0 and 'Export transfer complete. No model was started' in text,text[-1500:]
        assert 'Original attachments, artifact contents/catalogs' in text
        assert text.index('Original attachments, artifact contents/catalogs') < text.index('Transfer ALL')
        assert password not in text and sha(exported)==export_before
    runs=sorted((root/'work/config/transfers').iterdir())
    assert len(runs)==(3 if claude_export else 2)
    projects=[run for run in runs if (run/'projects').is_dir()]
    clouds=[run for run in runs if (run/'cloud').is_dir()]
    assert len(projects)==2 and len(clouds)==int(claude_export)
    oracles=[independent_check(run,password) for run in projects]
    assert all(r['visible_messages']==2 for r in oracles)
    for run in projects:
        report=(run/'MIGRATION_REPORT.txt').read_text()
        assert str(run/'continuation/run/workspace') in report and 'Verified selected-task losses' in report
        assert not (run/'continuation/run/evidence').exists()
    if claude_export:
        # Independent cloud AES-GCM/Scrypt reader; no OWL parser/decryptor imported.
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
        cloud=clouds[0];data=(cloud/'cloud/all.owlcloudsealed').read_bytes();magic=b'OWLSEALED\x01'
        assert data.startswith(magic)
        width=struct.unpack('>I',data[len(magic):len(magic)+4])[0]
        assert 0<width<=4096
        end=len(magic)+4+width;header=json.loads(data[len(magic)+4:end])
        assert (header['cipher'],header['kdf'],header['n'],header['r'],header['p'])==('AES-256-GCM','scrypt',32768,8,1)
        key=Scrypt(salt=base64.b64decode(header['salt']),length=32,n=32768,r=8,p=1).derive(password.encode())
        decoded=json.loads(AESGCM(key).decrypt(base64.b64decode(header['nonce']),data[end:],data[:end]))
        received=json.loads((cloud/'cloud/recipients/claude/OWL_CLOUD_CONTEXT.json').read_bytes())
        assert received==decoded and len(received['projects'])==len(received['conversations'])==1
        with zipfile.ZipFile(exported) as archive:
            source_chat=json.loads(archive.read('conversations.json'))[0]
        expected=[{'role':{'human':'user','assistant':'assistant'}[m['sender']],'text':m['text']}
                  for m in source_chat['chat_messages']]
        assert received['conversations'][0]['messages']==expected
        assert received['conversations'][0]['project_key']=='claude:synthetic-project'
        assert received['projects'][0]['title']=='Synthetic project'
        assert 'artifact contents/catalogs' in (cloud/'MIGRATION_REPORT.txt').read_text()
        assert not (cloud/'continuation').exists()
    listed=subprocess.check_output([str(sandbox),'continue','list','--json'],env=env,cwd=root/'work',text=True)
    catalog=json.loads(listed);assert len(catalog['tasks'])==2
    assert hashes(root/'sources')==source_before and sha(db)==db_before
    assert sha(practice)==PRACTICE_SHA
    assert not subprocess.check_output(['git','-C',str(checkout),'status','--porcelain'],text=True).strip()
    result={'status':('PASS_CLEAN_SOURCE_INSTALL_FREE_TRANSFER_AND_CLAUDE_EXPORT' if claude_export else
                       'PASS_CLEAN_SOURCE_INSTALL_FREE_TRANSFER'),
            'source_commit':head,'python':platform.python_version(),'machine':platform.machine(),
            'source_provenance':source_provenance,
            'platform':sys.platform,'installer_sha256':sha(checkout/'install.sh'),
            'matching_python_modules':len(modules),'default_install_location':True,
            'actual_installer_start_pty':True,'second_pty_os_sandbox':json.loads(probe_result),
            'genuine_preserved_history_messages':2,'completed_project_transfers':2,
            'claude_export_fixture':('synthetic schema-shaped ZIP; not a real corporate account' if claude_export else 'NOT_RUN'),
            'cloud_context_transfers':len(clouds),'cloud_independent_aes_zip_history_check':claude_export,
            'saved_tasks':len(catalog['tasks']),'independent_oracles':oracles,
            'source_and_relocated_native_db_unchanged':True,'fixture_sha256':PRACTICE_SHA,
            'original_fixture_db_sha256':original_fixture_db_sha,
            'fixture_scope_rebound_only':True,'credentials_inherited':False,
            'dependency_installation':('online PyPI, no cache, empty HOME, isolated source build' if online_install else
                                       'offline explicit wheelhouse, isolated source build'),
            'model_calls':0,'hosted_ci_started':False,'native_session_restored':False,
            'independent_human_usability':'NOT_RUN','new_linux_acceptance':False}
    (root/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ('checkout','root','practice','wheelhouse'):
        cli.add_argument('--'+name,type=Path,required=True)
    cli.add_argument('--expected-commit',required=True)
    cli.add_argument('--claude-export',action='store_true',help='Also test a synthetic Claude export in the free wizard')
    cli.add_argument('--online-install',action='store_true',help='Allow free package downloads from PyPI; no models')
    cli.add_argument('--source-provenance',choices=('authorized-github','anonymous-github','local-source'),
                     default='authorized-github')
    args=cli.parse_args()
    print(json.dumps(check(args.checkout.resolve(),args.root.resolve(),args.practice.resolve(),
                           args.wheelhouse.resolve(),args.expected_commit,
                           online_install=args.online_install,source_provenance=args.source_provenance,claude_export=args.claude_export)))
