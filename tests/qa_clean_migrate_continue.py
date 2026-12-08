#!/usr/bin/env python3
"""Clean install + genuine terminal wizard; model inference is explicit --live.

Default mode uses a deterministic fake OpenCode process and is workflow evidence
only. --live explicitly authorizes the selected installed client's model calls.
"""
import argparse
import hashlib
import json
import os
import platform
import re
import struct
from pathlib import Path
import pty
import secrets
import select
import signal
import subprocess
import sys
import tempfile
import time

PASSWORD = 'Synthetic private install QA password 2026!'


def native_linux_x86_64_runtime():
    """Reject known emulation before platform-labelled install/model QA.

    CPU metadata and process maps complement uname, which qemu-user can spoof.
    This is a preflight, not proof against a malicious host/hypervisor.
    """
    if sys.platform != 'linux' or platform.machine() != 'x86_64' or struct.calcsize('P') != 8:
        raise ValueError('native acceptance requires Linux x86_64 with a 64-bit interpreter')
    try:
        cpu = Path('/proc/cpuinfo').read_text()
        maps = Path('/proc/self/maps').read_text()
    except OSError as exc:
        raise ValueError('native CPU/process preflight unavailable') from exc
    vendors = set(re.findall(r'^vendor_id\s*:\s*(\S+)', cpu, re.M))
    flags = re.findall(r'^flags\s*:\s*(.*)', cpu, re.M)
    if (not vendors or not vendors <= {'GenuineIntel', 'AuthenticAMD', 'HygonGenuine'}
            or not flags or any('lm' not in value.split() for value in flags)
            or 'qemu' in (cpu + maps).lower()):
        raise ValueError('native x86_64 preflight rejected CPU metadata or QEMU process maps')
    return {'cpu_vendor_ids': sorted(vendors), 'cpu_long_mode': True,
            'qemu_in_cpu_or_process_maps': False}


def require_runtime(expected_python=None, expected_machine=None, *, native_linux_x86_64=False):
    """Fail before install/inference if a platform-labelled QA run is misplaced."""
    runtime = {'python': platform.python_version(), 'machine': platform.machine(),
               'platform': sys.platform, 'pointer_bits': struct.calcsize('P') * 8}
    version = '.'.join(str(n) for n in sys.version_info[:2])
    if expected_python is not None and version != expected_python:
        raise ValueError('expected Python ' + expected_python + ', found ' + version)
    if expected_machine is not None and runtime['machine'] != expected_machine:
        raise ValueError('expected machine ' + expected_machine + ', found ' + runtime['machine'])
    if expected_machine == 'x86_64' and runtime['pointer_bits'] != 64:
        raise ValueError('x86_64 acceptance requires a 64-bit interpreter')
    if native_linux_x86_64:
        runtime['native_linux_x86_64_preflight'] = native_linux_x86_64_runtime()
    return runtime


def hashes(root):
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file()}


def fixture(root):
    home=root/'home';home.mkdir(mode=0o700)
    parent=root/'sources';parent.mkdir()
    for name in ('Alpha','Tickets'):
        p=parent/name;p.mkdir()
        (p/'README.md').write_text('# Synthetic ' + name + '\n')
    source=parent/'Tickets'
    (source/'tickets.py').write_text('def ticket(n):\n    raise NotImplementedError\n')
    marker='OWL-'+secrets.token_hex(4).upper()
    store=home/'.codex/sessions';store.mkdir(parents=True)
    rows=[{'type':'session_meta','payload':{'cwd':str(source)}},
          {'type':'response_item','payload':{'type':'message','role':'user','content':[
              {'type':'input_text','text':f'Agreed ticket format: prefix {marker}, colon, n+37 with five zero-padded digits.'}]}}]
    (store/'fixture.jsonl').write_text('\n'.join(json.dumps(x) for x in rows)+'\n')
    return home,parent,marker


def environment(root, home):
    env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','LC_ALL','TMPDIR','TERM','USER','LOGNAME')}
    env.update(HOME=str(home),OWL_CONFIG_HOME=str(root/'config'),
               OWL_INSTALL_ROOT=str(root/'installed'),OWL_BIN_DIR=str(root/'bin'),
               OWL_PYTHON=sys.executable,PIP_CONFIG_FILE=os.devnull,PIP_DISABLE_PIP_VERSION_CHECK='1')
    return env


def live_environment(env, args):
    """Select native credential locations without changing OWL source HOME."""
    result=dict(env)
    if args.agent in ('gemini','hermes'):
        result['OWL_GEMINI_AUTH_HOME']=str(args.gemini_auth_home.expanduser().resolve())
        result['OWL_HERMES_RUNTIME']=str(args.hermes_runtime.expanduser().resolve())
    if args.agent=='codex':result['CODEX_HOME']=str(args.codex_home.expanduser().resolve())
    if args.agent=='claude':
        result['OWL_CLAUDE_AUTH_HOME']=str(args.claude_auth_home.expanduser().resolve())
        if args.claude_config_dir is not None:
            result['CLAUDE_CONFIG_DIR']=str(args.claude_config_dir.expanduser().resolve())
    return result


def fake_opencode(root, env):
    """A subprocess fixture, never described as real agent acceptance."""
    bin=root/'fake-bin';bin.mkdir()
    path=bin/'opencode'
    path.write_text('#!'+sys.executable+'\n'+
        'import json,pathlib\n'
        'p=pathlib.Path.cwd(); h=json.loads((p/"OWL_HANDOFF_CONTEXT.json").read_text())\n'
        'text=h["history"][0]["messages"][0]["content"]; prefix=text.split("prefix ")[1].split(",")[0]\n'
        '(p/"src/tickets.py").write_text("def ticket(n):\\n    return f\\\""+prefix+":{n+37:05d}\\\"\\n")\n'
        'print(json.dumps({"type":"text","part":{"text":"synthetic subprocess completed"}}))\n'
        'print(json.dumps({"type":"step_finish","part":{"reason":"stop"}}))\n')
    path.chmod(0o700)
    # execvp can continue searching PATH after an invalid executable. Offline
    # fault injection must never fall through to an installed real client.
    return {**env,'PATH':str(bin)}


def terminal(executable,env,cwd,steps,timeout=230,transcript_path=None):
    master,slave=pty.openpty()
    process=subprocess.Popen([str(executable)],stdin=slave,stdout=slave,stderr=slave,
                             cwd=cwd,env=env,start_new_session=True)
    os.close(slave)
    pending='';transcript='';deadline=time.monotonic()+timeout
    try:
        def read_chunk():
            readable,_,_=select.select([master],[],[],0.2)
            if not readable:return None
            try:return os.read(master,65536)
            except OSError:return b''
        for expected,answer in steps:
            while expected not in pending:
                if time.monotonic()>deadline:raise RuntimeError('wizard timeout at '+expected)
                chunk=read_chunk()
                if chunk:
                    decoded=chunk.decode('utf-8','replace');pending+=decoded;transcript+=decoded
                elif chunk==b'' or process.poll() is not None:
                    raise RuntimeError('wizard stopped before '+expected)
            pending=pending.split(expected,1)[1]
            os.write(master,(answer+'\n').encode())
        while True:
            if time.monotonic()>deadline:raise RuntimeError('wizard did not finish')
            chunk=read_chunk()
            if chunk:transcript+=chunk.decode('utf-8','replace')
            elif chunk==b'':break
            elif process.poll() is not None:
                # Drain the PTY after process exit so trailing errors are retained.
                continue
        return process.wait(timeout=3),transcript
    finally:
        try:
            if process.poll() is None:
                # PTY EOF can arrive just before child exit becomes waitable.
                # Reap that exit before signalling a disappearing process group.
                try:process.wait(timeout=0.2)
                except subprocess.TimeoutExpired:
                    try:os.killpg(process.pid,signal.SIGKILL)
                    except ProcessLookupError:pass
                    process.wait()
        finally:
            os.close(master)
            if transcript_path is not None:
                Path(transcript_path).write_text(transcript)


def steps(parent, secret=PASSWORD, *, agent="opencode"):
    selection={"opencode": ("3,4", "2"), "gemini": ("3,4", "1"), "hermes": ("3,5", "2"), "codex": ("1,2", "2"), "claude": ("1,2", "1")}[agent]
    existing = agent in ('codex', 'claude')
    task_file = 'tickets.py' if existing else 'src/tickets.py'
    plan = [('Choose:','6'),('Source numbers','1'),
        ('Parent directory containing local project folders:',str(parent)),
        ('Recipient numbers',selection[0]),('Type YES:','YES'),
        ('New local OWL backup passphrase',secret),('Repeat local backup passphrase',secret),
        ('Project to continue:','2'),('Continue in:',selection[1]),
        ('What should the new agent do?',
         f'Implement ticket(n) in {task_file} using the previously agreed format. Change only {task_file}.'),
        ('Type YES:','YES'),('Allow edits to existing files','YES')]
    if not existing:
        plan.append(('New file paths to allow','src/tickets.py'))
    return plan


def verify_prepared(root, env, *, python=None):
    runs=list((root/'config/transfers').glob('run-*'))
    assert len(runs)==1
    transfer=runs[0]
    python=Path(python) if python is not None else root/'installed/venv/bin/python'
    code=('import sys,json,workledger; from workledger.library_migration import verify_library; '
          'from workledger.native_continuation import verify_workspace; '
          'print(json.dumps({"library":verify_library(sys.argv[1],sys.stdin.read()),'
          '"workspace":verify_workspace(sys.argv[2],sys.argv[3]),"module":workledger.__file__}))')
    checked=subprocess.run([str(python),'-c',code,str(transfer/'projects'),
                           str(transfer/'continuation/source.owltransfer'),str(transfer/'continuation/run')],
                           cwd=root,env=env,input=PASSWORD,capture_output=True,text=True,timeout=30,check=True)
    check=json.loads(checked.stdout)
    assert check['library']['recipient_workspaces']==4
    if python == root/'installed/venv/bin/python':
        assert Path(check['module']).is_relative_to(root/'installed/venv'),check['module']
    return transfer,check


def verify(root, marker, env, *, python=None, agent='opencode'):
    runs=list((root/'config/transfers').glob('run-*'))
    assert len(runs)==1
    transfer=runs[0]
    dest=transfer/'continuation/run'
    receipt=json.loads((dest/'evidence/receipt.json').read_text())
    assert receipt['status']=='NATIVE_AGENT_RESPONDED',receipt
    assert receipt['target']==agent,receipt
    existing = agent in ('codex', 'claude')
    task_file = 'tickets.py' if existing else 'src/tickets.py'
    assert receipt['added_files']==(0 if existing else 1) and receipt['changed_files']==(1 if existing else 0)
    if not existing:
        assert receipt['approved_new_files']==[task_file]
    python=Path(python) if python is not None else root/'installed/venv/bin/python'
    code='import runpy,json,sys; f=runpy.run_path(sys.argv[1])["ticket"]; print(json.dumps([f(n) for n in (0,2,17)]))'
    checked=subprocess.run([str(python),'-I','-B','-c',code,str(dest/'workspace'/task_file)],
                           env=env,capture_output=True,text=True,timeout=10,check=True)
    assert json.loads(checked.stdout)==[f'{marker}:{n+37:05d}' for n in (0,2,17)]
    verify_prepared(root,env,python=python)
    return {'status':'PASS','verified_recipient_workspaces':4,'independent_cases_passed':3,
            'continuation_status':receipt['status'],'new_files':receipt.get('approved_new_files',[]),
            'task_receipt_sha256':hashlib.sha256((dest/'evidence/receipt.json').read_bytes()).hexdigest()}


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument('--repo',type=Path,default=Path(__file__).parents[1])
    cli.add_argument('--live',action='store_true')
    cli.add_argument('--wheel',type=Path,help='Install this fixed local release wheel instead of the checkout')
    cli.add_argument('--wheelhouse',type=Path,help='Resolve dependencies only from this local directory')
    cli.add_argument('--test-update',action='store_true',help='Reinstall the same candidate before wizard acceptance')
    cli.add_argument('--expect-python',help='Require this interpreter major.minor before any installation/call')
    cli.add_argument('--expect-machine',help='Require this platform.machine value before any installation/call')
    cli.add_argument('--require-native-linux-x86_64',action='store_true',
                     help='Reject foreign CPU metadata or QEMU maps before installation/calls')
    cli.add_argument('--recover-missing-cli',action='store_true',
                     help='Fixture only: retain a missing-client transfer, then run it through menu 7')
    cli.add_argument('--recover-spawn-failure',action='store_true',
                     help='Fixture only: provoke a real OS exec refusal, then recover through menu 7')
    cli.add_argument('--allow-auth-blocked',action='store_true',
                     help='Record BLOCKED (not PASS) if native auth status rejects the call')
    cli.add_argument('--agent', choices=('opencode','gemini','hermes','codex','claude'), default='opencode')
    cli.add_argument('--codex-home',type=Path,default=Path(os.environ.get('CODEX_HOME', str(Path.home()/'.codex'))))
    cli.add_argument('--claude-auth-home',type=Path,default=Path.home(),
                     help='Personal native OAuth home; only the Claude child sees it')
    cli.add_argument('--claude-config-dir',type=Path,default=os.environ.get('CLAUDE_CONFIG_DIR'),
                     help='Explicit alternate native profile; unset preserves the default keychain identity')
    cli.add_argument('--hermes-runtime', type=Path, default=Path.home()/'.hermes/hermes-agent')
    cli.add_argument('--gemini-auth-home', type=Path, default=Path.home(),
                     help='Explicit personal credential-home for native loader; no credential copy')
    args=cli.parse_args()
    if not args.live and args.agent != 'opencode':
        cli.error('the offline fixture supports only opencode; use --live for real clients')
    if args.recover_missing_cli and args.recover_spawn_failure:
        cli.error('choose one recovery failure')
    recover = args.recover_missing_cli or args.recover_spawn_failure
    if recover and args.live:
        cli.error('recovery fault injection uses only the deterministic fixture, never live inference')
    try:
        runtime=require_runtime(args.expect_python,args.expect_machine,
                                native_linux_x86_64=args.require_native_linux_x86_64)
    except ValueError as exc:
        cli.error(str(exc))
    root=Path(tempfile.mkdtemp(prefix='owl-clean-wizard-')).resolve();root.chmod(0o700)
    print('Synthetic QA evidence: '+str(root),file=sys.stderr,flush=True)
    home,parent,marker=fixture(root);env=environment(root,home)
    before={'projects':hashes(parent),'sessions':hashes(home/'.codex')}
    repo=args.repo.resolve();work=root/'work';work.mkdir()
    if args.wheel is not None:env['OWL_WHEEL']=str(args.wheel.resolve())
    if args.wheelhouse is not None:env['OWL_WHEELHOUSE']=str(args.wheelhouse.resolve())
    with (root/'install.log').open('wb') as log:
        subprocess.run(['sh',str(repo/'install.sh')],cwd=work,env=env,
                       stdin=subprocess.DEVNULL,stdout=log,stderr=log,timeout=240,check=True)
        if args.test_update:
            installed=root/'installed/venv/bin/python'
            location=subprocess.check_output([str(installed),'-I','-c',
                'import workledger; print(workledger.__file__)'],cwd=work,env=env,text=True).strip()
            module=Path(location);original=module.read_bytes()
            module.write_bytes(original+b'\n# Isolated QA same-version update sentinel\n')
            subprocess.run(['sh',str(repo/'install.sh')],cwd=work,env=env,
                           stdin=subprocess.DEVNULL,stdout=log,stderr=log,timeout=240,check=True)
            assert module.read_bytes()==original,'same-version update did not replace installed package bytes'
    python=root/'installed/venv/bin/python'
    check=subprocess.run([str(python),'-c','import workledger; print(workledger.__file__)'],
                         cwd=work,env=env,capture_output=True,text=True,check=True)
    assert str(root/'installed/venv') in check.stdout and str(repo) not in check.stdout
    if not args.live:env=fake_opencode(root,env)
    else:
        env=live_environment(env,args)
    first_env=env
    if args.recover_missing_cli:
        empty=root/'empty-bin';empty.mkdir()
        first_env={**env,'PATH':str(empty)}
    if args.recover_spawn_failure:
        client=root/'fake-bin/opencode';original_client=client.read_bytes()
        client.write_text('invalid native executable format\n')
    code,transcript=terminal(root/'bin/owl',first_env,work,steps(parent,agent=args.agent))
    if recover:
        expected='NATIVE_CLIENT_SETUP_REQUIRED' if args.recover_spawn_failure else 'NATIVE_CLI_MISSING'
        assert code==2 and 'Continuation: '+expected in transcript,transcript[-1800:]
        assert '7. Run prepared task' in transcript
        transfer,prepared=verify_prepared(root,env)
        assert prepared['workspace']['files_changed']==prepared['workspace']['files_added']==0
        assert not (transfer/'continuation/run/evidence').exists()
        backups=hashes(transfer/'projects')
        if args.recover_spawn_failure:
            assert 'Saved launch diagnostics:' in transcript
            retained=transfer/'continuation/run'
            diagnostics=list(retained.glob('setup-failure-*/evidence/receipt.json'))
            assert len(diagnostics)==1
            failure=json.loads(diagnostics[0].read_text())
            assert failure['native_process_started'] is False and failure['provider_call_attempted'] is False
            diagnostic_hashes={str(p.relative_to(retained)):hashlib.sha256(p.read_bytes()).hexdigest()
                               for p in retained.glob('setup-failure-*/evidence/*') if p.is_file()}
            client.write_bytes(original_client)
        (root/'setup-blocked-terminal.log').write_text(transcript)
        plan=[('Choose:','7'),('Prepared continuation or migration folder:',str(transfer)),
              ('Run native opencode model now?','YES'),('Allow LOCAL changes','YES'),
              ('Type YES:','YES'),('New file paths to allow','src/tickets.py')]
        code,recovery=terminal(root/'bin/owl',env,work,plan)
        assert 'backup passphrase' not in recovery
        assert hashes(transfer/'projects')==backups
        if args.recover_spawn_failure:
            assert all(hashlib.sha256((retained/p).read_bytes()).hexdigest()==h for p,h in diagnostic_hashes.items())
        (root/'recovery-terminal.log').write_text(recovery)
        transcript+='\n'+recovery
    assert PASSWORD not in transcript,'backup passphrase was echoed'
    assert marker not in transcript,'history content was echoed in the wizard'
    (root/'terminal.log').write_text(transcript)
    assert 'Verified 4 recipient contexts' in transcript
    if args.allow_auth_blocked and code==2 and 'Continuation: NEEDS_NATIVE_CLI_LOGIN' in transcript:
        transfer,checked=verify_prepared(root,env)
        assert checked['workspace']['target']==args.agent
        assert checked['workspace']['files_changed']==checked['workspace']['files_added']==0
        assert not (transfer/'continuation/run/evidence').exists()
        result={'status':'BLOCKED','reason':'NEEDS_NATIVE_CLI_LOGIN','verified_recipient_workspaces':4,
                'independent_cases_passed':0,'provider_call_attempted':False}
    else:
        assert code==0,transcript[-1800:]
        result=verify(root,marker,env,agent=args.agent)
    if recover:
        result.update(recovered_after=expected,reused_verified_transfer=True,
                      new_backup_password_prompt=False)
        if args.recover_spawn_failure:
            result.update(native_process_started_before_recovery=False,launch_diagnostics_retained=True)
    assert hashes(parent)==before['projects'] and hashes(home/'.codex')==before['sessions']
    result.update(clean_install=True,installed_package_used=True,pty_wizard=True,
                  fixed_wheel_sha256=hashlib.sha256(args.wheel.read_bytes()).hexdigest() if args.wheel else None,
                  update_tested=args.test_update,
                  native_client=('real '+args.agent+' CLI') if args.live else 'deterministic subprocess fixture',
                  target=args.agent,
                  runtime=runtime,
                  live=args.live,sources_unchanged=True,passphrase_hidden=True,history_content_not_echoed=True,
                  installed_module=str(Path(check.stdout.strip()).relative_to(root)),
                  passphrase_entry_count=transcript.count('New local OWL backup passphrase'),
                  evidence_directory=str(root))
    assert result['passphrase_entry_count']==1
    (root/'result.json').write_text(json.dumps(result,indent=2))
    print(json.dumps(result))


if __name__=='__main__':main()
