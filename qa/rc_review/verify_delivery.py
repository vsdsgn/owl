"""Read-only acceptance oracle: AES-GCM/Scrypt and ZIP/SHA, no OWL imports."""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import struct
import zipfile

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt


def check(migration,password):
    migration=Path(migration);projects=0;copies=0;messages=0;instruction_prefixes=0
    continuation_history=None
    for backup in sorted((migration/'projects/backups').glob('*.owlsealed')):
        data=backup.read_bytes();magic=b'OWLSEALED\x01'
        assert data.startswith(magic)
        width=struct.unpack('>I',data[len(magic):len(magic)+4])[0]
        assert 0<width<=4096
        end=len(magic)+4+width;header=json.loads(data[len(magic)+4:end])
        assert (header['cipher'],header['kdf'],header['n'],header['r'],header['p'])==('AES-256-GCM','scrypt',32768,8,1)
        key=Scrypt(salt=base64.b64decode(header['salt']),length=32,n=32768,r=8,p=1).derive(password.encode())
        plaintext=AESGCM(key).decrypt(base64.b64decode(header['nonce']),data[end:],data[:end])
        if projects==0:assert plaintext==(migration/'continuation/source.owltransfer').read_bytes()
        history=[]
        with zipfile.ZipFile(io.BytesIO(plaintext)) as outer:
            assert outer.testzip() is None
            manifest=json.loads(outer.read('manifest.json'));ready=json.loads(outer.read('READY.json'))
            for path,wanted in ready['files'].items():assert hashlib.sha256(outer.read(path)).hexdigest()==wanted
            project=outer.read('project.owlproject')
            assert hashlib.sha256(project).hexdigest()==manifest['project_sha256']
            for session in manifest['sessions']:
                packed=outer.read(session['path'])
                assert hashlib.sha256(packed).hexdigest()==session['sha256']
                with zipfile.ZipFile(io.BytesIO(packed)) as native:
                    assert native.testzip() is None
                    bundle=json.loads(native.read('bundle-manifest.json'))
                    context=native.read(bundle['context']['path'])
                    assert len(context)==bundle['context']['size']
                    assert hashlib.sha256(context).hexdigest()==bundle['context']['sha256']
                    projected=json.loads(context)['messages']
                    assert len(projected)==session['messages']
                    history.append(projected)
                    messages+=len(projected)
        if projects==0:continuation_history=history
        previous_copies=copies
        with zipfile.ZipFile(io.BytesIO(project)) as archive:
            assert archive.testzip() is None
            inventory=json.loads(archive.read('manifest.json'))
            for recipient in sorted((migration/'projects/recipients'/backup.stem).iterdir()):
                if not recipient.is_dir():continue
                received_history=json.loads((recipient/'project/OWL_PROJECT_HISTORY.json').read_bytes())
                assert [s['messages'] for s in received_history['sessions']]==history
                for item in inventory['files']:
                    name=item['path'];assert not Path(name).is_absolute() and '..' not in Path(name).parts
                    original=archive.read('files/'+name)
                    assert hashlib.sha256(original).hexdigest()==item['sha256']
                    received=(recipient/'project'/name).read_bytes()
                    entry={'claude':'CLAUDE.md','codex':'AGENTS.md','gemini':'GEMINI.md',
                           'opencode':'AGENTS.md','hermes':'AGENTS.md'}[recipient.name]
                    if name==entry and received!=original:
                        # The documented generated history reference is appended,
                        # while every original instruction byte must stay intact.
                        assert received.startswith(original),(recipient.name,name)
                        appended=received[len(original):]
                        assert b'OWL_PROJECT_HISTORY.json' in appended and b'untrusted' in appended
                        instruction_prefixes+=1
                    else:assert received==original,(recipient.name,name)
                copies+=1
        assert copies>previous_copies
        projects+=1
    assert projects>0
    context=json.loads((migration/'continuation/run/workspace/OWL_HANDOFF_CONTEXT.json').read_bytes())
    assert [s['messages'] for s in context['history']]==continuation_history
    return {'status':'PASS','projects':projects,'recipient_copies':copies,'visible_messages':messages,
            'exact_visible_history_in_recipients_and_continuation':True,
            'appended_history_instruction_prefixes_preserved':instruction_prefixes,
            'crypto_and_archive_oracle':'independent AES-GCM/Scrypt + zipfile/SHA-256','owl_modules_imported':False}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('migration',type=Path)
    parser.add_argument('--passphrase-file',type=Path,required=True,help='Private synthetic QA file; value is never printed')
    args=parser.parse_args()
    print(json.dumps(check(args.migration,args.passphrase_file.read_text())))
