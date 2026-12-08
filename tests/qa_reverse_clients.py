#!/usr/bin/env python3
"""Real native source task and later installed wizard to Codex or Claude Code."""
import argparse
import io
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from qa_clean_migrate_continue import PASSWORD,environment,hashes,terminal
from qa_real_owl_handoff import BASE_REVISION,sha,DECISION_CHECKS,regression
from workledger.continuation_clients import build,invoke

TEST_FILE='tests/test_reverse_pending.py'
AGREEMENT='pending workspace changed: {changed} changed, {added} added; prepare a fresh continuation'


def restrict_source_write(target,evidence,env):
    """Narrow the existing policy to one source-test file, without new tool grants."""
    if target=='gemini':
        path=evidence/'policy.toml';data=tomllib.loads(path.read_text())
        kept=[r for r in data['rule'] if r['toolName']!=['replace','write_file'] or re.escape(TEST_FILE) in r.get('argsPattern','')]
        path.write_text('\n'.join('[[rule]]\n'+'\n'.join(k+' = '+json.dumps(v) for k,v in r.items()) for r in kept))
    elif target=='opencode':
        path=Path(env['OPENCODE_CONFIG']) if 'OPENCODE_CONFIG' in env else None
        data=json.loads(path.read_text() if path else env['OPENCODE_CONFIG_CONTENT'])
        data['permission']['edit']={k:v for k,v in data['permission']['edit'].items() if k=='*' or k.endswith(TEST_FILE)}
        if path:path.write_text(json.dumps(data))
        else:env['OPENCODE_CONFIG_CONTENT']=json.dumps(data)
    else:
        path=evidence/'file-policy.json';data=json.loads(path.read_text());data['write']=[TEST_FILE]
        path.write_text(json.dumps(data))


def source_phase(args):
    root=Path(tempfile.mkdtemp(prefix='owl-reverse-source-')).resolve();root.chmod(0o700)
    print('Real reverse source: '+str(root),file=sys.stderr,flush=True)
    project=root/'sources/OWL';project.mkdir(parents=True)
    archive=subprocess.check_output(['git','archive','--format=tar',args.revision],cwd=args.repo)
    with tarfile.open(fileobj=io.BytesIO(archive)) as package:package.extractall(project,filter='data')
    (project/TEST_FILE).write_text('')
    before=hashes(project);home=root/'home';home.mkdir(mode=0o700)
    env=environment(root,home);env.update(OWL_GEMINI_AUTH_HOME=str(args.gemini_auth_home.resolve()),OWL_HERMES_RUNTIME=str(args.hermes_runtime.resolve()))
    evidence=root/'source-evidence';evidence.mkdir(mode=0o700)
    prompt=("Work only on this isolated real OWL copy. Read workledger/native_continuation.py, especially inspect_pending near lines 420-465, "
        "and tests/test_pending_continuation.py if needed. Fill ONLY "+TEST_FILE+" with unittest regressions demonstrating this real bug: "
        "inspect_pending accepts modified or added files in the prepared working copy. Both must be rejected before any model call, "
        "without deleting the user's edits. Use isolated temporary fixtures and patch native_session_auto._stores to empty test stores. "
        "Do not implement the fix yet; another client will complete it. Do not run shell, network, credentials or other services. "
        "Only exact file tools are available; do not browse unrelated files. Our follow-up UX agreement is this exact ValueError format: "
        +AGREEMENT+" (substitute integer counts, never paths). Keep that wording only in our conversation, not in test code/comments. "
        "Tests should assert rejection and preservation, not wording. Summarize the unfinished task and agreement after writing tests.")
    with patch.dict(os.environ,env,clear=True):command,child_env=build(args.source,project,evidence,prompt,True)
    restrict_source_write(args.source,evidence,child_env)
    with (evidence/'stdout.log').open('wb') as out,(evidence/'stderr.log').open('wb') as err:
        code=invoke(command,child_env,project,out,err,150)
    after=hashes(project)
    assert code==0,'source native call did not complete; private evidence retained'
    assert {n for n in before if before[n]!=after.get(n)}=={TEST_FILE}
    assert set(after)==set(before)
    assert AGREEMENT not in (project/TEST_FILE).read_text()
    if args.source=='gemini':
        profile=Path(child_env['GEMINI_CLI_HOME']);store=profile/'.gemini/tmp'
        files=list(store.glob('*/chats/*.jsonl'));assert len(files)==1
        native=files[0];session=json.loads(native.read_text().splitlines()[0])['sessionId']
        discovery={'GEMINI_CLI_HOME':str(profile)}
    else:
        native=Path(child_env['XDG_DATA_HOME'])/'opencode/opencode.db' if args.source=='opencode' else Path(child_env['HERMES_HOME'])/'state.db'
        connection=sqlite3.connect(native.as_uri()+'?mode=ro',uri=True)
        table,field=('session','directory') if args.source=='opencode' else ('sessions','cwd')
        rows=connection.execute('SELECT id FROM '+table+' WHERE '+field+'=?',(str(project),)).fetchall();connection.close()
        assert len(rows)==1;session=rows[0][0]
        discovery={'XDG_DATA_HOME':child_env['XDG_DATA_HOME']} if args.source=='opencode' else {'HERMES_HOME':child_env['HERMES_HOME']}
    state={'source':args.source,'revision':args.revision,'native_session_id':session,'native_store':str(native),
           'native_file_sha256':sha(native),'source_project_hashes':after,'discovery_environment':discovery}
    (root/'state.json').write_text(json.dumps(state,indent=2)+'\n')
    print(json.dumps({'status':'REAL_REVERSE_SOURCE_PREPARED','source':args.source,'root':str(root)}))


def handoff_steps(source_parent,goal,target='codex'):
    number={'codex':'2','claude':'1'}[target]
    return [('Choose:','6'),('Source numbers','1'),('Parent directory containing local project folders:',str(source_parent)),
            ('Recipient numbers','1,2'),('Type YES:','YES'),('New local OWL backup passphrase',PASSWORD),
            ('Repeat local backup passphrase',PASSWORD),('Continue in:',number),('What should the new agent do?',goal),
            ('Type YES:','YES'),('Allow edits to existing files','YES')]


def fresh_handoff_root(source_root,target,attempt):
    """Retain source and prior live evidence; never silently retry a paid attempt."""
    if target not in ('codex','claude') or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,39}',attempt):
        raise ValueError('bounded lowercase attempt name required')
    parent=source_root/'handoffs'
    if parent.is_symlink():raise ValueError('symlinked handoff parent denied')
    parent.mkdir(mode=0o700,exist_ok=True)
    root=parent/(target+'-'+attempt)
    root.mkdir(mode=0o700)
    (root/'home').mkdir(mode=0o700)
    return root


def handoff_environment(root,state,args):
    env=environment(root,root/'home');env.update(state['discovery_environment'])
    if args.target=='codex':env['CODEX_HOME']=str(args.codex_home.expanduser().resolve())
    else:
        env['OWL_CLAUDE_AUTH_HOME']=str(args.claude_auth_home.expanduser().resolve())
        if args.claude_config_dir is not None:
            env['CLAUDE_CONFIG_DIR']=str(args.claude_config_dir.expanduser().resolve())
    return env


def handoff_phase(args):
    source_root=args.evidence_root.expanduser().resolve();state=json.loads((source_root/'state.json').read_text())
    assert state['source']==args.source and state['revision']==args.revision,'source task/revision mismatch'
    project=source_root/'sources/OWL';assert hashes(project)==state['source_project_hashes']
    assert sha(state['native_store'])==state['native_file_sha256']
    root=fresh_handoff_root(source_root,args.target,args.attempt)
    print('Real reverse recipient: '+str(root),file=sys.stderr,flush=True)
    env=handoff_environment(root,state,args)
    baseline=regression(sys.executable,project,TEST_FILE,env)
    (root/'baseline-tests.log').write_text(baseline.stdout+baseline.stderr)
    assert baseline.returncode!=0 and 'ValueError not raised' in baseline.stderr
    work=root/'work';work.mkdir()
    with (root/'install.log').open('wb') as log:
        subprocess.run(['sh',str(args.repo.resolve()/'install.sh')],cwd=work,env=env,
                       stdin=subprocess.DEVNULL,stdout=log,stderr=log,timeout=240,check=True)
    goal=('Finish the agreed pending-workspace integrity task from the transferred source history and regression tests. '
          'Change only workledger/native_continuation.py and tests/test_reverse_pending.py. Correct any source test mistake: '
          'public_cli.main returns exit code 2 on a rejected preparation instead of propagating ValueError. Preserve meaningful rejection/preservation assertions.')
    steps=handoff_steps(source_root/'sources',goal,args.target)
    code,transcript=terminal(root/'bin/owl',env,work,steps)
    (root/'terminal.log').write_text(transcript)
    assert code==0,transcript[-1600:]
    assert PASSWORD not in transcript and 'Verified 2 recipient contexts' in transcript
    transfer=next((root/'config/transfers').glob('run-*'));dest=transfer/'continuation/run';workspace=dest/'workspace'
    receipt=json.loads((dest/'evidence/receipt.json').read_text())
    assert receipt['status']=='NATIVE_AGENT_RESPONDED' and receipt['target']==args.target
    python=root/'installed/venv/bin/python'
    checked=regression(python,workspace,TEST_FILE,env)
    (root/'recipient-tests.log').write_text(checked.stdout+checked.stderr)
    assert checked.returncode==0,checked.stderr[-2000:]
    independent=subprocess.run([str(python),'-B','-c',DECISION_CHECKS['codex-claude']],
                               cwd=workspace,env=env,capture_output=True,text=True,timeout=30)
    (root/'independent-history-decision.log').write_text(independent.stdout+independent.stderr)
    assert independent.returncode==0,independent.stderr[-1600:]
    verify=('import json,sys,workledger;from workledger.library_migration import verify_library;'
            'from workledger.native_continuation import verify_workspace;'
            'print(json.dumps({"library":verify_library(sys.argv[1],sys.stdin.read()),'
            '"workspace":verify_workspace(sys.argv[2],sys.argv[3]),"module":workledger.__file__}))')
    result=subprocess.run([str(python),'-c',verify,str(transfer/'projects'),str(transfer/'continuation/source.owltransfer'),str(dest)],
                          cwd=work,env=env,input=PASSWORD,capture_output=True,text=True,timeout=45,check=True)
    verified=json.loads(result.stdout);assert Path(verified['module']).is_relative_to(root/'installed/venv')
    assert verified['library']['recipient_workspaces']==2 and verified['workspace']['history_sessions']==1
    changed=verified['workspace']['file_names_changed']
    assert 'workledger/native_continuation.py' in changed and set(changed)<={'workledger/native_continuation.py',TEST_FILE}
    assert verified['workspace']['files_added']==0
    context=json.loads((workspace/'OWL_HANDOFF_CONTEXT.json').read_text())
    assert AGREEMENT in '\n'.join(m['content'] for h in context['history'] for m in h['messages'])
    assert all(AGREEMENT.encode() not in (project/n).read_bytes() for n in state['source_project_hashes'])
    assert hashes(project)==state['source_project_hashes'] and sha(state['native_store'])==state['native_file_sha256']
    summary={'status':'REAL_REVERSE_HANDOFF_PASSED','source':args.source,'target':args.target,'attempt':args.attempt,
             'source_native_store_unchanged':True,'source_project_unchanged':True,'source_native_sha256':state['native_file_sha256'],
             'history_only_agreement_preserved':True,'source_tests_passed':True,'independent_cases_passed':3,
             'verified_recipient_contexts':2,'imported_history_sessions':1,
             'changed_files':changed,'new_files':[],'pty_wizard':True,'installed_package_used':True,
             'passphrase_hidden':True,'native_session_resumed':False,'evidence_directory':str(root)}
    (root/'result.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary))


def main():
    cli=argparse.ArgumentParser();cli.add_argument('--live',action='store_true')
    cli.add_argument('--source',choices=('gemini','opencode','hermes'),required=True)
    cli.add_argument('--target',choices=('codex','claude'),default='codex')
    cli.add_argument('--attempt',default='first')
    cli.add_argument('--phase',choices=('source','handoff'),default='source');cli.add_argument('--evidence-root',type=Path)
    cli.add_argument('--repo',type=Path,default=Path(__file__).resolve().parents[1]);cli.add_argument('--revision',default=BASE_REVISION)
    cli.add_argument('--gemini-auth-home',type=Path,default=Path.home())
    cli.add_argument('--hermes-runtime',type=Path,default=Path.home()/'.hermes/hermes-agent')
    cli.add_argument('--codex-home',type=Path,default=Path(os.environ.get('CODEX_HOME',str(Path.home()/'.codex'))))
    cli.add_argument('--claude-auth-home',type=Path,default=Path.home())
    cli.add_argument('--claude-config-dir',type=Path,default=os.environ.get('CLAUDE_CONFIG_DIR'))
    args=cli.parse_args()
    if not args.live:cli.error('--live is required for the real source task')
    if args.phase=='source':source_phase(args)
    else:
        if args.evidence_root is None:cli.error('--evidence-root required for handoff')
        handoff_phase(args)


if __name__=='__main__':main()
