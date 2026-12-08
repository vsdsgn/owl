#!/usr/bin/env python3
"""Real installed menu 7 acceptance; --live explicitly permits native model usage.

Only synthetic clean-wizard fixtures are accepted. Default creates a saved task by
hiding the CLI for the migration phase; --saved-fixture reuses a prior blocked one.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from qa_clean_migrate_continue import (
    PASSWORD, environment, fixture, hashes, live_environment, steps, terminal, verify, verify_prepared,
)


def saved_fixture(path):
    root=Path(path).expanduser().absolute()
    if root.is_symlink():
        raise ValueError('synthetic fixture must not be symlinked')
    result=json.loads((root/'result.json').read_text())
    if (result.get('status')!='BLOCKED' or result.get('target')!='claude' or
            result.get('reason')!='NEEDS_NATIVE_CLI_LOGIN' or result.get('provider_call_attempted') is not False):
        raise ValueError('only an unattempted synthetic Claude auth-blocked QA fixture is supported')
    rows=[json.loads(line) for line in (root/'home/.codex/sessions/fixture.jsonl').read_text().splitlines()]
    content=rows[1]['payload']['content'][0]['text']
    match=re.fullmatch(r'Agreed ticket format: prefix (OWL-[A-F0-9]{8}), colon, n\+37 with five zero-padded digits\.',content)
    if not match or rows[0]['payload']['cwd']!=str(root/'sources/Tickets'):
        raise ValueError('expected synthetic history-only ticket fixture')
    return root,match.group(1)


def recovery_steps(transfer):
    return [('Choose:','7'),('Prepared continuation or migration folder:',str(transfer)),
            ('Run native claude model now?','YES'),('Allow LOCAL changes','YES'),('Type YES:','YES')]


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--live',action='store_true',help='Explicitly permit one real native Claude task invocation')
    cli.add_argument('--repo',type=Path,default=Path(__file__).parents[1])
    cli.add_argument('--saved-fixture',type=Path)
    cli.add_argument('--claude-auth-home',type=Path,default=Path.home())
    cli.add_argument('--claude-config-dir',type=Path,default=os.environ.get('CLAUDE_CONFIG_DIR'))
    args=cli.parse_args();args.agent='claude'
    if not args.live:cli.error('--live is required; this script invokes the real Claude CLI')
    source,marker=saved_fixture(args.saved_fixture) if args.saved_fixture else (None,None)
    root=Path(tempfile.mkdtemp(prefix='owl-saved-claude-')).resolve();root.chmod(0o700)
    print('Synthetic saved-task evidence: '+str(root),file=sys.stderr,flush=True)
    if source is None:
        home,parent,marker=fixture(root);source=root
    else:
        home=root/'home';home.mkdir(mode=0o700)
        parent=source/'sources'
    original={'projects':hashes(parent),'history':hashes(source/'home/.codex')}
    env=environment(root,home);work=root/'work';work.mkdir()
    with (root/'install.log').open('wb') as log:
        subprocess.run(['sh',str(args.repo.resolve()/'install.sh')],cwd=work,env=env,
                       stdin=subprocess.DEVNULL,stdout=log,stderr=log,timeout=240,check=True)
    python=root/'installed/venv/bin/python';env=live_environment(env,args)
    if args.saved_fixture is None:
        empty=root/'empty-bin';empty.mkdir()
        code,first=terminal(root/'bin/owl',{**env,'PATH':str(empty)},work,steps(parent,agent='claude'))
        assert code==2 and 'Continuation: NATIVE_CLI_MISSING' in first
        assert PASSWORD not in first and marker not in first
        (root/'setup-blocked-terminal.log').write_text(first)
    transfer,prepared=verify_prepared(source,env,python=python)
    assert Path(prepared['module']).is_relative_to(root/'installed/venv')
    assert prepared['workspace']['target']=='claude'
    assert prepared['workspace']['files_changed']==prepared['workspace']['files_added']==0
    assert not (transfer/'continuation/run/evidence').exists()
    backups=hashes(transfer/'projects');archive=transfer/'continuation/source.owltransfer'
    archive_hash=hashlib.sha256(archive.read_bytes()).hexdigest()
    code,transcript=terminal(root/'bin/owl',env,work,recovery_steps(transfer))
    (root/'terminal.log').write_text(transcript)
    assert code==0,transcript[-1600:]
    assert 'backup passphrase' not in transcript and PASSWORD not in transcript and marker not in transcript
    result=verify(source,marker,env,python=python,agent='claude')
    _,checked=verify_prepared(source,env,python=python)
    assert Path(checked['module']).is_relative_to(root/'installed/venv')
    receipt=transfer/'continuation/run/evidence/receipt.json';before=receipt.read_bytes()
    repeated=subprocess.run([str(root/'bin/owl'),'continue','pending',str(transfer),'--approve-model-call'],
                            cwd=work,env=env,capture_output=True,text=True,timeout=15)
    assert repeated.returncode==2 and 'already attempted' in repeated.stderr
    assert receipt.read_bytes()==before
    assert hashes(parent)==original['projects'] and hashes(source/'home/.codex')==original['history']
    assert hashes(transfer/'projects')==backups and hashlib.sha256(archive.read_bytes()).hexdigest()==archive_hash
    result.update(clean_install=True,installed_package_used=True,pty_wizard=True,target='claude',live=True,
                  native_client='real claude CLI',reused_verified_transfer=True,new_backup_password_prompt=False,
                  repeat_denied=True,sources_unchanged=True,backups_unchanged=True,archive_unchanged=True,
                  history_content_not_echoed=True,passphrase_hidden=True,
                  installed_module=str(Path(checked['module']).relative_to(root)),
                  prior_blocker='NEEDS_NATIVE_CLI_LOGIN' if args.saved_fixture else 'NATIVE_CLI_MISSING',
                  source_fixture=str(source),evidence_directory=str(root))
    (root/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))


if __name__=='__main__':main()
