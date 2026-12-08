#!/usr/bin/env python3
"""Real source CLI -> isolated OWL checkout -> installed PTY wizard -> real recipient.

Only the newly created native source session is copied into the isolated discovery
store. Credential stores and existing sessions are never copied, read or removed.
Source/final phases are separate so a failed local check cannot repeat paid work.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import uuid

from qa_clean_migrate_continue import PASSWORD, environment, hashes, live_environment, terminal
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from workledger.native_continuation import _cli_args, _run_native
from qa.rc_review.linux_acceptance import auto_project_number, verify_auto_selection

BASE_REVISION='54b907237518d1a2406a5018f7fc915edf0c5656'
TASKS={
    'codex-claude':{
        'source':'codex','target':'claude','test_file':'tests/test_pending_workspace_integrity.py',
        'changed_file':'workledger/native_continuation.py',
        'agreement':'pending workspace changed: {changed} changed, {added} added; prepare a fresh continuation',
        'brief':"inspect_pending currently verifies the immutable import but accepts edits/additions in the prepared workspace. Add regression tests showing that both changed existing files and new files must be rejected before any model invocation; user edits must remain intact. Do not implement the fix yet.",
        'history_decision':"For the follow-up fix we agree this exact privacy-preserving ValueError text: pending workspace changed: {changed} changed, {added} added; prepare a fresh continuation (substitute integer counts). Never include filenames or paths in that message. Keep this UX wording only in our conversation, not in test files or comments. Tests should assert rejection and preservation, not the message wording.",
        'goal':'Finish the agreed pending-workspace integrity task from the transferred history and source regression tests. Change only workledger/native_continuation.py.',
    },
    'claude-codex':{
        'source':'claude','target':'codex','test_file':'tests/test_wizard_selection_integrity.py',
        'changed_file':'workledger/quickstart.py',
        'agreement':'Selection rejected; enter only listed numbers.',
        'brief':"_choose currently accepts a mixture such as 1,999 by silently selecting 1. Add regression tests requiring invalid/out-of-range/empty tokens to reject the entire selection for single and multiple selection. Valid whitespace-separated-around-comma numeric choices and existing cancellation must keep working. Do not implement the fix yet.",
        'history_decision':"For the follow-up fix, every rejected numeric selection must print exactly this hint on its own line: Selection rejected; enter only listed numbers. Do not echo the raw input. Keep this UX wording only in our conversation, not in test files or comments. Tests should demonstrate rejection/re-prompt/cancellation without asserting this hint.",
        'goal':'Finish the agreed wizard selection validation task from the transferred history and source regression tests. Change only workledger/quickstart.py.',
    },
}
for _source,_base in (('codex','codex-claude'),('claude','claude-codex')):
    for _target in ('gemini','opencode','hermes'):
        TASKS[_source+'-'+_target]={**TASKS[_base],'target':_target,'decision_check':_base}


def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def recipients(target):
    return ('gemini','opencode','hermes') if target in ('gemini','opencode','hermes') else ('claude','codex')


def compatible_source(state,direction):
    old=TASKS.get(state.get('direction'));new=TASKS[direction]
    if old is None:return False
    return all(old[key]==new[key] for key in ('source','test_file','changed_file','agreement','goal'))


def plan(parent,target,goal,project_number=None,*,prepare_only=False):
    targets=recipients(target)
    steps=[('Choose:','6'),('Source numbers','auto' if project_number else '1')]
    steps += ([('Detected project numbers',project_number)] if project_number else
              [('Parent directory containing local project folders:',str(parent))])
    steps += [('Recipient numbers','3,4,5' if len(targets)==3 else '1,2'),('Type YES:','YES'),
            ('New local OWL backup passphrase',PASSWORD),('Repeat local backup passphrase',PASSWORD),
            ('Continue in:',str(targets.index(target)+1)),
            ('What should the new agent do?',goal)]
    if prepare_only:
        return steps+[('Start a native model with this project and history?', 'no')]
    steps += [('Type YES:','YES'),('Allow edits to existing files','YES')]
    if len(targets)==3:steps.append(('New file paths to allow',''))
    return steps


def source_command(agent,project,prompt,evidence,session_id):
    command=_cli_args(agent,project,prompt,evidence,allow_write=True)
    if agent=='codex':
        command=[part for part in command if part!='--ephemeral'];command.insert(2,'--json')
    else:
        command=[part for part in command if part!='--no-session-persistence']
        command=command[:-2]+['--session-id',session_id]+command[-2:]
    return command


def source_session(agent,project,session_id,args,days):
    uuid.UUID(session_id)  # Only the just-created UUID is eligible, never a store-wide scan.
    if agent=='codex':
        candidates=[p for day in sorted(set(days)) for p in
                    (args.codex_home/'sessions'/day).glob('rollout-*-'+session_id+'.jsonl')]
        if len(candidates)!=1:raise ValueError('new native Codex rollout not found')
        return candidates[0]
    encoded=re.sub(r'[^a-zA-Z0-9]','-',str(project))
    profile=args.claude_config_dir or args.claude_auth_home/'.claude'
    native=profile/'projects'/encoded/(session_id+'.jsonl')
    if not native.is_file():raise ValueError('new native Claude session not found')
    return native


def source_phase(args):
    task=TASKS[args.direction]
    root=Path(tempfile.mkdtemp(prefix='owl-real-project-')).resolve();root.chmod(0o700)
    print('Real OWL task evidence: '+str(root),file=sys.stderr,flush=True)
    project=root/'sources/OWL';project.mkdir(parents=True)
    revision=subprocess.check_output(['git','rev-parse',args.revision],cwd=args.repo,text=True).strip()
    archive=subprocess.check_output(['git','archive','--format=tar',revision],cwd=args.repo)
    with tarfile.open(fileobj=io.BytesIO(archive)) as package:
        package.extractall(project,filter='data')
    home=root/'home';home.mkdir(mode=0o700)
    env=environment(root,home)
    env['CODEX_HOME']=str(args.codex_home.expanduser().resolve())
    env['OWL_CLAUDE_AUTH_HOME']=str(args.claude_auth_home.expanduser().resolve())
    if args.claude_config_dir is not None:env['CLAUDE_CONFIG_DIR']=str(args.claude_config_dir.expanduser().resolve())
    before=hashes(project);evidence=root/'source-evidence';evidence.mkdir(mode=0o700)
    prompt=('Work only on this isolated copy of the real OWL repository. Read the relevant implementation '
            'and existing nearby tests, then write ONLY '+task['test_file']+'. No network, deployment, '
            'credentials, external services or unrelated projects. Do not run commands outside this copy. '
            'This is the first half of a real cross-client development task; another client will finish it. '
            +task['brief']+' '+task['history_decision']+' In your final reply summarize the pending work and our agreement.')
    session_id=str(uuid.uuid4())
    command=source_command(task['source'],project,prompt,evidence,session_id)
    if task['source']=='codex':
        native_env=env
    else:
        native_env={k:v for k,v in env.items() if k in (
            'PATH','LANG','LC_ALL','TMPDIR','TERM','USER','LOGNAME','CLAUDE_CONFIG_DIR')}
        native_env['HOME']=str(args.claude_auth_home.expanduser().resolve())
    for name in ('stdout.log','stderr.log'):(evidence/name).touch(mode=0o600)
    started=datetime.now(timezone.utc).strftime('%Y/%m/%d')
    with (evidence/'stdout.log').open('wb') as out,(evidence/'stderr.log').open('wb') as err:
        result=_run_native(command,cwd=project,stdout=out,stderr=err,timeout=150,env=native_env)
    assert result.returncode==0,'source CLI failed; inspect private evidence'
    after=hashes(project)
    assert set(after)-set(before)=={task['test_file']},'source must add only its real regression file'
    assert all(after[n]==v for n,v in before.items()),'source changed existing OWL files'
    assert all(task['agreement'].encode() not in (project/n).read_bytes() for n in after), 'history-only agreement leaked into source files'
    if task['source']=='codex':
        events=[json.loads(line) for line in (evidence/'stdout.log').read_text().splitlines() if line.strip()]
        session_id=next(row['thread_id'] for row in events if row.get('type')=='thread.started')
        store=home/'.codex/sessions'
    else:
        encoded=re.sub(r'[^a-zA-Z0-9]','-',str(project))
        store=home/'.claude/projects'/encoded
    native=source_session(task['source'],project,session_id,args,[started,datetime.now(timezone.utc).strftime('%Y/%m/%d')])
    store.mkdir(parents=True,mode=0o700)
    copied=store/native.name
    shutil.copyfile(native,copied);copied.chmod(0o600)
    assert sha(copied)==sha(native)
    assert task['agreement'] in copied.read_text(),'native source history lacks the agreed UX criterion'
    state={'direction':args.direction,'revision':revision,'source_session_id':session_id,
           'native_source_session':str(native),'copied_source_session':str(copied),
           'source_session_sha256':sha(native),'source_project_hashes':after,
           'source_test_sha256':sha(project/task['test_file'])}
    (root/'state.json').write_text(json.dumps(state,indent=2)+'\n')
    (root/'state.json').chmod(0o600)
    print(json.dumps({'status':'REAL_SOURCE_TASK_PREPARED','direction':args.direction,'root':str(root),
                      'native_session_sha256':state['source_session_sha256']}))


def regression(python,project,test_file,env):
    return subprocess.run([str(python),'-B','-m','unittest','discover','-s','tests','-p',Path(test_file).name],
                          cwd=project,env={**env,'PYTHONDONTWRITEBYTECODE':'1'},
                          capture_output=True,text=True,timeout=45)


DECISION_CHECKS={
    'codex-claude':r'''
import json,tempfile
from pathlib import Path
from unittest.mock import patch
from workledger.native_continuation import prepare,inspect_pending
from workledger.unified_transfer import export_transfer
for changed,added in ((1,1),(2,0),(0,2)):
    with tempfile.TemporaryDirectory(prefix='owl-independent-integrity-') as name:
        root=Path(name);project=root/'original';project.mkdir()
        for n in range(2):(project/f'private-original-{n}.py').write_text('pass\n')
        archive=root/'source.owltransfer';dest=root/'run'
        with patch('workledger.native_session_auto._stores',return_value={'codex':root/'empty1','claude':root/'empty2'}):
            export_transfer(project,archive,'Continue',acknowledge_private_history=True)
        prepare(archive,'claude',dest,'Continue',acknowledge_private_history=True)
        for n in range(changed):(dest/f'workspace/private-original-{n}.py').write_text('edited\n')
        for n in range(added):(dest/f'workspace/private-new-{n}.py').write_text('new\n')
        before={str(p):p.read_bytes() for p in dest.rglob('*') if p.is_file()}
        try:inspect_pending(dest)
        except ValueError as exc:
            assert str(exc)==f'pending workspace changed: {changed} changed, {added} added; prepare a fresh continuation',str(exc)
        else:raise AssertionError('modified preparation accepted')
        assert before=={str(p):p.read_bytes() for p in dest.rglob('*') if p.is_file()}
print(json.dumps({'independent_history_decision_cases':3}))
''',
    'claude-codex':r'''
import io,json
from workledger.quickstart import _choose
cases=0
for multiple in (False,True):
    for bad in ('1,999','1,','1,,2','2,0','1,x'):
        answers=iter((bad,'q'));out=io.StringIO()
        try:_choose(['alpha','beta'],'Select: ',lambda _:next(answers),out,multiple=multiple)
        except ValueError as exc:assert 'cancelled' in str(exc)
        else:raise AssertionError('invalid mixture partially accepted')
        assert 'Selection rejected; enter only listed numbers.' in out.getvalue().splitlines()
        assert bad not in out.getvalue()
        cases+=1
print(json.dumps({'independent_history_decision_cases':cases}))
''',
}


def check_decision(run_root,task,env):
    transfer=next((run_root/'config/transfers').glob('run-*'))
    decision=TASKS[task].get('decision_check',task)
    checked=subprocess.run([str(run_root/'installed/venv/bin/python'),'-B','-c',DECISION_CHECKS[decision]],
                           cwd=transfer/'continuation/run/workspace',env=env,
                           capture_output=True,text=True,timeout=30)
    (run_root/'independent-history-decision.log').write_text(checked.stdout+checked.stderr)
    assert checked.returncode==0,checked.stderr[-2000:]
    return json.loads(checked.stdout)


def handoff_phase(args):
    root=args.evidence_root.expanduser().resolve();state=json.loads((root/'state.json').read_text())
    assert compatible_source(state,args.direction),'saved native source describes a different task'
    task=TASKS[args.direction];project=root/'sources/OWL'
    assert hashes(project)==state['source_project_hashes'],'source copy changed since its native task'
    assert sha(state['native_source_session'])==sha(state['copied_source_session'])==state['source_session_sha256']
    run_root=root
    if args.attempt is not None:
        assert re.fullmatch(r'[a-zA-Z0-9_-]{1,40}',args.attempt)
        run_root=root/'attempts'/args.attempt;run_root.mkdir(parents=True)
    env=environment(run_root,root/'home')
    if not args.prepare_only:
        env=live_environment(env,argparse.Namespace(
            agent=task['target'],codex_home=args.codex_home,claude_auth_home=args.claude_auth_home,
            claude_config_dir=args.claude_config_dir,gemini_auth_home=args.gemini_auth_home,
            hermes_runtime=args.hermes_runtime))
    if args.wheel is not None:
        env['OWL_WHEEL']=str(args.wheel.resolve())
    if args.wheelhouse is not None:
        env['OWL_WHEELHOUSE']=str(args.wheelhouse.resolve())
        env['PIP_NO_INDEX']='1'
    before=regression(sys.executable,project,task['test_file'],env)
    (run_root/'baseline-tests.log').write_text(before.stdout+before.stderr)
    assert before.returncode!=0 and 'FAILED (failures=' in before.stderr,'expected a genuine failing source regression'
    work=run_root/'work';work.mkdir()
    with (run_root/'install.log').open('wb') as log:
        subprocess.run(['sh',str(args.repo.resolve()/'install.sh')],cwd=work,env=env,
                       stdin=subprocess.DEVNULL,stdout=log,stderr=log,timeout=240,check=True)
    python=run_root/'installed/venv/bin/python'
    number=None
    if args.auto_source:
        catalog_run=subprocess.run([str(run_root/'bin/owl'),'projects','--json'],
                                   cwd=work,env=env,capture_output=True,text=True,timeout=30,check=True)
        catalog=json.loads(catalog_run.stdout)
        (run_root/'source-catalog.json').write_text(json.dumps(catalog,indent=2)+'\n')
        number=auto_project_number(catalog,project,task['source'])
    code,transcript=terminal(run_root/'bin/owl',env,work,
                             plan(root/'sources',task['target'],task['goal'],number,prepare_only=args.prepare_only),
                             transcript_path=run_root/'terminal.log')
    (run_root/'terminal.log').write_text(transcript)
    (run_root/'wizard-exit.json').write_text(json.dumps({'exit_code':code,'auto_source':args.auto_source,
                                                       'prepare_only':args.prepare_only})+'\n')
    verify_handoff(root,run_root,args.direction,env)


def verify_handoff(root,run_root,direction,env):
    """Offline recheck of retained output; never reinstall or repeat inference."""
    state=json.loads((root/'state.json').read_text());task=TASKS[direction];project=root/'sources/OWL'
    assert compatible_source(state,direction),'saved native source describes a different task'
    saved=json.loads((run_root/'wizard-exit.json').read_text());code=saved['exit_code']
    deferred=saved.get('prepare_only',False)
    transcript=(run_root/'terminal.log').read_text()
    if saved['auto_source']:
        verify_auto_selection(json.loads((run_root/'source-catalog.json').read_text()),
                              project,transcript,task['source'])
    python=run_root/'installed/venv/bin/python';work=run_root/'work'
    assert code==0,transcript[-1800:]
    target_count=len(recipients(task['target']))
    assert PASSWORD not in transcript and f'Verified {target_count} recipient contexts' in transcript
    runs=list((run_root/'config/transfers').glob('run-*'));assert len(runs)==1
    transfer=runs[0];destination=transfer/'continuation/run';workspace=destination/'workspace'
    if deferred:
        assert not (destination/'evidence').exists(),'deferred task must not have native-call evidence'
    else:
        receipt=json.loads((destination/'evidence/receipt.json').read_text())
        assert receipt['status']=='NATIVE_AGENT_RESPONDED' and receipt['target']==task['target']
        assert receipt['changed_files']==1 and receipt['added_files']==0
    check=regression(python,workspace,task['test_file'],env)
    (run_root/'recipient-tests.log').write_text(check.stdout+check.stderr)
    if deferred:
        assert check.returncode!=0 and 'FAILED (failures=' in check.stderr,'deferred task must remain unfinished'
    else:
        assert check.returncode==0,check.stderr[-2000:]
    verifier=('import json,sys,workledger; from workledger.library_migration import verify_library; '
              'from workledger.native_continuation import verify_workspace; '
              'print(json.dumps({"library":verify_library(sys.argv[1],sys.stdin.read()),'
              '"workspace":verify_workspace(sys.argv[2],sys.argv[3]),"module":workledger.__file__}))')
    inspected=subprocess.run([str(python),'-c',verifier,str(transfer/'projects'),
                              str(transfer/'continuation/source.owltransfer'),str(destination)],
                             cwd=work,env=env,input=PASSWORD,capture_output=True,text=True,timeout=45,check=True)
    checked=json.loads(inspected.stdout)
    assert Path(checked['module']).is_relative_to(run_root/'installed/venv')
    assert checked['library']['recipient_workspaces']==target_count
    assert checked['workspace']['history_sessions']==1
    assert checked['workspace']['file_names_changed']==([] if deferred else [task['changed_file']])
    if deferred:
        assert checked['workspace']['files_added']==0
        from workledger.native_continuation import inspect_pending
        assert inspect_pending(transfer)['target']==task['target']
    context=json.loads((workspace/'OWL_HANDOFF_CONTEXT.json').read_text())
    assert task['agreement'] in '\n'.join(m['content'] for h in context['history'] for m in h['messages'])
    assert hashes(project)==state['source_project_hashes']
    assert sha(state['native_source_session'])==sha(state['copied_source_session'])==state['source_session_sha256']
    # This agreement was present only in genuine native history, not source files or the new goal.
    assert task['agreement'] not in task['goal']
    assert all(task['agreement'].encode() not in (project/n).read_bytes() for n in state['source_project_hashes'])
    result={'status':'PREPARED_NO_INFERENCE' if deferred else 'REAL_OWL_HANDOFF_PASSED',
            'direction':direction,'revision':state['revision'],
            'native_source_session_sha256':state['source_session_sha256'],
            'source_regression_was_failing':True,'recipient_regression_passed':not deferred,
            'history_decision_absent_from_source_files_and_goal':True,
            'history_decision_present_in_imported_visible_messages':True,
            'verified_recipient_workspaces':target_count,'changed_files':[] if deferred else [task['changed_file']],
            'migration_recipients':list(recipients(task['target'])),
            'imported_native_history_sessions':1,
            'new_files':[],'original_copy_and_native_history_unchanged':True,
            'installed_package_used':True,'pty_wizard':True,'passphrase_hidden':True,
            'automatic_source_selected':saved['auto_source'],
            'provider_call_attempted':not deferred,'task_continuation_verified':not deferred,
            'native_session_resumed':False,'evidence_directory':str(run_root),'source_root':str(root)}
    if not deferred:
        result.update(check_decision(run_root,direction,env))
    from qa.rc_review.verify_delivery import check as check_delivery
    result['independent_delivery']=check_delivery(transfer,PASSWORD)
    (run_root/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--live',action='store_true')
    cli.add_argument('--direction',choices=TASKS,required=True)
    cli.add_argument('--phase',choices=('source','handoff','check'),default='source')
    cli.add_argument('--evidence-root',type=Path)
    cli.add_argument('--attempt',help='Explicit fresh migration attempt; preserves all prior evidence')
    cli.add_argument('--auto-source',action='store_true',help='Select the genuine native source through the installed catalog')
    cli.add_argument('--prepare-only',action='store_true',help='Decline inference and retain the verified pending task; not live acceptance')
    cli.add_argument('--wheel',type=Path,help='Frozen local OWL wheel for a clean installation')
    cli.add_argument('--wheelhouse',type=Path,help='Offline secure dependency wheels')
    cli.add_argument('--repo',type=Path,default=Path(__file__).parents[1])
    cli.add_argument('--revision',default=BASE_REVISION)
    cli.add_argument('--codex-home',type=Path,default=Path(os.environ.get('CODEX_HOME',str(Path.home()/'.codex'))))
    cli.add_argument('--claude-auth-home',type=Path,default=Path.home())
    cli.add_argument('--claude-config-dir',type=Path,default=os.environ.get('CLAUDE_CONFIG_DIR'))
    cli.add_argument('--gemini-auth-home',type=Path,default=Path.home())
    cli.add_argument('--hermes-runtime',type=Path,default=Path.home()/'.hermes/hermes-agent')
    args=cli.parse_args()
    if args.prepare_only and args.phase=='source':cli.error('--prepare-only cannot create a native source session')
    if args.auto_source and args.phase=='source':cli.error('--auto-source is for handoff/check, not source regeneration')
    if args.phase!='check' and not args.live and not args.prepare_only:
        cli.error('--live explicitly authorizes the real native task invocation')
    if args.phase=='source':source_phase(args)
    else:
        if args.evidence_root is None:cli.error('--evidence-root is required for handoff')
        if args.phase=='handoff':handoff_phase(args)
        else:
            root=args.evidence_root.resolve();run_root=root/'attempts'/args.attempt if args.attempt else root
            env=environment(run_root,root/'home')
            if (run_root/'wizard-exit.json').is_file():
                verify_handoff(root,run_root,args.direction,env)
            else:
                # Older retained trials predate complete wizard-output capture.
                # Preserve their original decision-only check without inventing
                # automatic-selection/full-reverification evidence.
                result=json.loads((run_root/'result.json').read_text())
                result.update(check_decision(run_root,args.direction,env))
                (run_root/'result.json').write_text(json.dumps(result,indent=2)+'\n')
                print(json.dumps(result))


if __name__=='__main__':main()
