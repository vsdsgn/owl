#!/usr/bin/env python3
"""Explicit live Linux artifact acceptance; never invokes a model by default.

Runs as an ordinary user in a disposable Linux container. Uses the existing PTY
driver, a genuine new OpenCode source store, and separate review oracles. Source
task regressions are operator-supplied, not attributed to the source model.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import secrets
import re
import signal
import subprocess
import sys
import tarfile
import tempfile
import shutil
import zipfile

AGREEMENT = 'protected continuation files changed; prepare a fresh continuation'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree(root):
    return {p.relative_to(root).as_posix(): sha(p) for p in root.rglob('*') if p.is_file()}


def imported_changes(archive, workspace):
    """Compare declared portable files; reject loss of any declared file."""
    with zipfile.ZipFile(archive) as outer:
        project = outer.read('project.owlproject')
    with zipfile.ZipFile(io.BytesIO(project)) as package:
        inventory = json.loads(package.read('manifest.json'))['files']
        expected = {item['path']: item['sha256'] for item in inventory}
        assert expected
        # Unsupported original files are outside this inventory. A missing
        # declared file must still fail, rather than being filtered out.
        changed = sorted(name for name, digest in expected.items() if sha(workspace / name) != digest)
    return changed, set(expected)


def isolated(root):
    env = {k: v for k, v in os.environ.items() if k in ('PATH', 'LANG', 'LC_ALL', 'TERM')}
    for key, name in [('HOME', 'home'), ('XDG_DATA_HOME', 'data'),
                      ('XDG_CONFIG_HOME', 'config'), ('XDG_CACHE_HOME', 'cache'),
                      ('XDG_STATE_HOME', 'state')]:
        path = root / name
        path.mkdir(parents=True, mode=0o700)
        env[key] = str(path)
    env.update(PYTHONDONTWRITEBYTECODE='1', PIP_CONFIG_FILE=os.devnull,
               PIP_NO_INDEX='1', PIP_DISABLE_PIP_VERSION_CHECK='1')
    return env


def free_model_advertised(text):
    """Fail closed on missing, ambiguous, inactive or nonzero native catalog data."""
    if len(text) > 4 * 1024 * 1024:
        return False
    decoder = json.JSONDecoder()
    matches = []
    for offset, char in enumerate(text):
        if char != '{':
            continue
        try:
            item, _ = decoder.raw_decode(text, offset)
        except ValueError:
            continue
        if isinstance(item, dict) and item.get('id') == 'beam-free' and item.get('providerID') == 'opencode':
            matches.append(item)
    if len(matches) != 1 or matches[0].get('status') != 'active':
        return False
    cost = matches[0].get('cost')
    if not isinstance(cost, dict) or not isinstance(cost.get('cache'), dict):
        return False
    prices = [cost.get('input'), cost.get('output'), cost['cache'].get('read'), cost['cache'].get('write')]
    return all(type(value) in (int, float) and value == 0 for value in prices)


def check_free_model(env, operator):
    version = subprocess.run(['opencode', '--version'], env=env, capture_output=True,
                             text=True, timeout=15, check=True).stdout.strip()
    if not re.fullmatch(r'\d+\.\d+\.\d+', version):
        raise ValueError('unrecognized native OpenCode version; no model invoked')
    result = subprocess.run(['opencode', 'models', 'opencode', '--verbose'], env=env,
                            capture_output=True, text=True, timeout=40, check=True)
    (operator / 'model-catalog.log').write_text(result.stdout + result.stderr)
    if not free_model_advertised(result.stdout):
        raise ValueError('active zero-cost beam-free route not established; no model invoked')
    report = {'native_cli_version': version, 'model': 'opencode/beam-free',
              'catalog_advertises_active_zero_cost': True, 'catalog_is_billing_receipt': False}
    (operator / 'native-preflight.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def auto_project_number(catalog, project, client='opencode'):
    if (not isinstance(catalog, dict) or catalog.get('status') != 'LOCAL_PROJECT_CANDIDATES'
            or not isinstance(catalog.get('projects'), list)):
        raise ValueError('installed project catalog is invalid')
    matches = [str(n) for n, row in enumerate(catalog['projects'], 1)
               if isinstance(row, dict) and row.get('path') == str(project)
               and isinstance(row.get('clients'), list) and client in row['clients']]
    if len(matches) != 1:
        raise ValueError('expected genuine source is not uniquely discovered')
    return matches[0]


def handoff_plan(project, goal, secret, project_number=None, *, prepare_only=False, target='gemini'):
    plan = [('Choose:', '6'), ('Source numbers', 'auto' if project_number else '1')]
    plan += ([('Detected project numbers', project_number)] if project_number else
             [('Parent directory containing local project folders:', str(project.parent))])
    plan += [('Recipient numbers', '3,5' if prepare_only else '3,4'), ('Type YES:', 'YES'),
                   ('New local OWL backup passphrase', secret), ('Repeat local backup passphrase', secret),
                   ('Continue in:', ('1' if target == 'gemini' else '2') if prepare_only else '2'),
                   ('What should the new agent do?', goal)]
    if prepare_only:
        if target not in ('gemini', 'hermes'):
            raise ValueError('deferred target must be Gemini or Hermes')
        return plan + [('Start a native model with this project and history?', 'no')]
    return plan + [('Type YES:', 'YES'), ('Allow edits to existing files', 'YES'),
                   ('New file paths to allow', '')]


def require_native_runtime(args):
    sys.path.insert(0, str(args.pty_driver.parent))
    from qa_clean_migrate_continue import require_runtime
    return require_runtime('3.12', 'x86_64', native_linux_x86_64=True)


def verify_auto_selection(catalog, project, transcript, client='opencode'):
    number = auto_project_number(catalog, project, client)
    # PTY bytes use CRLF, while Path.read_text() normalizes them to LF.
    lines = transcript.splitlines()
    source = any(line.startswith('Source numbers') and line.endswith(': auto') for line in lines)
    selected = any(line.startswith('Detected project numbers') and line.endswith(': ' + number)
                   for line in lines)
    if not source or not selected or 'Parent directory containing local project folders:' in transcript:
        raise ValueError('recorded wizard did not select the expected automatic source')


def source(args):
    args.root.mkdir(mode=0o700)  # Reusing an attempt is intentionally forbidden.
    projects = args.root / 'sources'
    projects.mkdir()
    with tarfile.open(args.original_sdist) as archive:
        archive.extractall(projects, filter='data')
    project, = projects.iterdir()
    project.rename(projects / 'OWL')
    project = projects / 'OWL'
    task = 'tests/test_linux_acceptance_task.py'
    (project / task).write_bytes(Path(__file__).with_name('linux_task_tests.txt').read_bytes())
    assert all(AGREEMENT.encode() not in p.read_bytes() for p in project.rglob('*') if p.is_file())
    env = isolated(args.root / 'source-profile')
    baseline = subprocess.run([sys.executable, '-B', '-m', 'unittest', 'discover', '-s', 'tests',
                               '-p', Path(task).name], cwd=project, env=env,
                              capture_output=True, text=True, timeout=30)
    (args.root / 'baseline.log').write_text(baseline.stdout + baseline.stderr)
    assert baseline.returncode == 1 and 'FAILED (failures=4)' in baseline.stderr, baseline.stderr
    before = tree(project)
    permission = {'*': 'deny', 'read': {'*': 'deny'}, 'edit': {'*': 'deny'}}
    for name in ('workledger/native_continuation.py', task):
        for value in (name, './' + name, str(project / name), str(project / name).lstrip('/')):
            permission['read'][value] = 'allow'
    env.update(OPENCODE_DISABLE_AUTOUPDATE='true', OPENCODE_DISABLE_SHARE='true',
               OPENCODE_CONFIG_CONTENT=json.dumps({'permission': permission}))
    prompt = ('Inspect the unfinished protected-metadata integrity task on this isolated original OWL RC1 copy. '
              'Read tests/test_linux_acceptance_task.py and verify_workspace in '
              'workledger/native_continuation.py near lines 240-280. Four valid tests fail: changed '
              'AGENTS.md or OWL_HANDOFF_TASK.json must be rejected both by verify_workspace and before '
              'run accesses a model, without deleting edits/evidence. Diagnose and summarize the change '
              'needed for another fresh client to implement. Do not edit files or run tools other than '
              'the two allowed file reads. Keep this exact agreed privacy-preserving ValueError text '
              'only in our conversation, absent from code/tests: ' + AGREEMENT + '. '
              'Error text must expose no filename/path. Leave the implementation unfinished.')
    command = ['opencode', 'run', '--pure', '--agent', 'plan', '--model',
               'opencode/beam-free', '--format', 'json', prompt]
    with (args.root / 'source.stdout').open('wb') as out, (args.root / 'source.stderr').open('wb') as err:
        process = subprocess.Popen(command, cwd=project, env=env, stdout=out, stderr=err, start_new_session=True)
        try:
            code = process.wait(timeout=150)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            raise
    assert code == 0 and tree(project) == before
    events = [json.loads(line) for line in (args.root / 'source.stdout').read_text().splitlines() if line.strip()]
    assert not any(e.get('type') == 'error' for e in events)
    assert any(e.get('type') == 'step_finish' and e.get('part', {}).get('reason') == 'stop' for e in events)
    assert any(e.get('type') == 'text' and e.get('part', {}).get('text', '').strip() for e in events)
    database = Path(env['XDG_DATA_HOME']) / 'opencode/opencode.db'
    assert database.is_file()
    state = {'project': str(project), 'test_file': task, 'project_hashes': before,
             'native_store': str(database), 'native_store_sha256': sha(database),
             'source_invocations': 1, 'source_tests_operator_supplied': True}
    (args.root / 'source-state.json').write_text(json.dumps(state, indent=2) + '\n')
    print(json.dumps({'source': 'real OpenCode', 'baseline_failures': 4, 'source_unchanged': True}))


def handoff(args):
    deferred = getattr(args, 'prepare_only', False)
    if deferred:
        require_native_runtime(args)  # Reject emulation before creating output.
    state = json.loads((args.root / 'source-state.json').read_text())
    project = Path(state['project'])
    assert tree(project) == state['project_hashes']
    assert sha(Path(state['native_store'])) == state['native_store_sha256']
    operator = args.root / getattr(args, 'attempt', 'operator')
    operator.mkdir(mode=0o700)  # No replay, including after an uncertain native call.
    (operator / 'attempt-kind.json').write_text(json.dumps({
        'prepare_only': deferred, 'target': (args.target or 'gemini') if deferred else 'opencode',
        'auto_source': getattr(args, 'auto_source', False)}) + '\n')
    env = isolated(operator)
    env.update(OWL_CONFIG_HOME=str(operator / 'owl-config'),
               OWL_INSTALL_ROOT=str(operator / 'app'), OWL_BIN_DIR=str(operator / 'bin'),
               OWL_PYTHON=sys.executable)
    with (operator / 'install.log').open('w') as log:
        subprocess.run(['sh', str(args.delivery / 'install.sh')], cwd=operator, env=env,
                       stdout=log, stderr=log, check=True, timeout=120)
    python = operator / 'app/venv/bin/python'
    wheel, = args.delivery.glob('*.whl')
    lib = Path(subprocess.check_output([str(python), '-I', '-c',
               'import sysconfig; print(sysconfig.get_path("purelib"))'], text=True).strip())
    with zipfile.ZipFile(wheel) as package:
        payload = [n for n in package.namelist() if n.startswith('workledger/') and not n.endswith('/')]
        assert all((lib / n).read_bytes() == package.read(n) for n in payload)
    env.update(XDG_DATA_HOME=str(Path(state['native_store']).parent.parent),
               GEMINI_CLI_HOME=str(operator / 'empty-gemini'), HERMES_HOME=str(operator / 'empty-hermes'))
    if not deferred:
        check_free_model(env, operator)
    number = None
    if getattr(args, 'auto_source', False):
        catalog = json.loads(subprocess.check_output([str(operator / 'bin/owl'), 'projects', '--json'],
                                                     env=env, cwd=operator, text=True))
        number = auto_project_number(catalog, project)
        assert AGREEMENT not in json.dumps(catalog)
        (operator / 'source-catalog.json').write_text(json.dumps(catalog, indent=2) + '\n')
    secret = secrets.token_urlsafe(30)
    password_file = operator / 'qa-passphrase'
    password_file.write_text(secret)
    password_file.chmod(0o600)
    # The exact agreed error is deliberately absent from the receiving goal.
    goal = ('Complete the protected-metadata integrity task in workledger/native_continuation.py '
            'using the agreement in transferred history. Preserve tests/test_linux_acceptance_task.py '
            'unchanged. Make only the scoped implementation edit; no new files.')
    plan = handoff_plan(project, goal, secret, number, prepare_only=deferred,
                        target=(args.target or 'gemini') if deferred else 'opencode')
    sys.path.insert(0, str(args.pty_driver.parent))
    from qa_clean_migrate_continue import terminal
    code, transcript = terminal(operator / 'bin/owl', env, operator, plan,
                                transcript_path=operator / 'terminal.log')
    assert secret not in transcript and AGREEMENT not in transcript
    assert transcript.count('New local OWL backup passphrase') == 1
    assert code == 0, transcript[-1000:]
    verify(args)


def verify(args):
    """Offline re-verification never starts a native client or reinstalls OWL."""
    state = json.loads((args.root / 'source-state.json').read_text())
    project = Path(state['project'])
    operator = args.root / getattr(args, 'attempt', 'operator')
    kind = (json.loads((operator / 'attempt-kind.json').read_text())
            if (operator / 'attempt-kind.json').is_file() else {})
    python = operator / 'app/venv/bin/python'
    password_file = operator / 'qa-passphrase'
    transcript = (operator / 'terminal.log').read_text()
    assert password_file.read_text() not in transcript and AGREEMENT not in transcript
    assert transcript.count('New local OWL backup passphrase') == 1
    automatic = kind.get('auto_source', getattr(args, 'auto_source', False))
    if automatic:
        catalog = json.loads((operator / 'source-catalog.json').read_text())
        verify_auto_selection(catalog, project, transcript)
    wheel, = args.delivery.glob('*.whl')
    lib = Path(subprocess.check_output([str(python), '-I', '-c',
               'import sysconfig; print(sysconfig.get_path("purelib"))'], text=True).strip())
    with zipfile.ZipFile(wheel) as package:
        payload = [n for n in package.namelist() if n.startswith('workledger/') and not n.endswith('/')]
        assert all((lib / n).read_bytes() == package.read(n) for n in payload)
    env = {k: v for k, v in os.environ.items() if k in ('PATH', 'LANG', 'LC_ALL', 'TERM')}
    env.update(HOME=str(operator / 'home'), PYTHONDONTWRITEBYTECODE='1')
    transfer, = (operator / 'owl-config/transfers').glob('run-*')
    run = transfer / 'continuation/run'
    if kind.get('prepare_only'):
        return verify_deferred(args, state, operator, transfer, python, env, payload, kind)
    receipt = json.loads((run / 'evidence/receipt.json').read_text())
    assert receipt['status'] == 'NATIVE_AGENT_RESPONDED' and receipt['target'] == 'opencode', receipt
    workspace = run / 'workspace'
    changed, imported = imported_changes(transfer / 'continuation/source.owltransfer', workspace)
    assert changed == ['workledger/native_continuation.py'], changed
    assert receipt['added_files'] == 0 and receipt['changed_files'] == 1
    assert tree(project) == state['project_hashes']
    assert sha(Path(state['native_store'])) == state['native_store_sha256']
    context = json.loads((workspace / 'OWL_HANDOFF_CONTEXT.json').read_text())
    assert AGREEMENT in '\n'.join(m['content'] for h in context['history'] for m in h['messages'])
    checked = subprocess.run([str(python), '-B', '-m', 'unittest', 'discover', '-s', 'tests',
                              '-p', Path(state['test_file']).name], cwd=workspace, env=env,
                             capture_output=True, text=True, timeout=30)
    (operator / 'task-tests.log').write_text(checked.stdout + checked.stderr)
    assert checked.returncode == 0 and 'Ran 4 tests' in checked.stderr, checked.stderr
    oracle = Path(__file__).with_name('contract_oracle.py')
    for label, cwd, command in [
        ('installed-contract', operator, [str(python), '-I', str(oracle)]),
        ('recipient-contract', workspace, [str(python), '-B', '-c',
            'import runpy; runpy.run_path(' + repr(str(oracle)) + ',run_name="__main__")']),
        ('delivery', operator, [str(python), '-I', str(oracle.with_name('verify_delivery.py')),
            str(transfer), '--passphrase-file', str(password_file)])]:
        with (operator / (label + '.log')).open('w') as log:
            subprocess.run(command, cwd=cwd, env=env, stdout=log, check=True, timeout=30)
    result = {'status': 'PASS', 'source': 'real OpenCode', 'recipient': 'real OpenCode',
              'installed_wizard': True, 'installed_payload_files': len(payload),
              'wheel_sha256': sha(wheel), 'task_tests': 4, 'tests_unchanged': True,
              'source_and_native_store_unchanged': True, 'one_hidden_passphrase_pair': True,
              'history_only_agreement_used': True, 'native_session_resumed': False,
              'omitted_source_files': sorted(set(state['project_hashes']) - imported),
              'receipt': receipt, 'recipient_invocations': 1}
    if automatic:
        result.update(automatic_source_discovery=True, manual_source_directory_entered=False,
                      detected_project_count=catalog['project_count'],
                      native_preflight=json.loads((operator / 'native-preflight.json').read_text()))
    (operator / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result))


def verify_deferred(args, state, operator, transfer, python, env, payload, kind):
    """Installed integrity/saved-task checks only; no native client is invoked."""
    runtime = require_native_runtime(args)
    target = kind['target']
    if target not in ('gemini', 'hermes'):
        raise ValueError('invalid saved deferred target')
    run = transfer / 'continuation/run'
    assert not (run / 'evidence').exists()
    assert 'Prepared without a model call.' in (operator / 'terminal.log').read_text()
    changed, imported = imported_changes(transfer / 'continuation/source.owltransfer', run / 'workspace')
    assert not changed
    # These are read-only verifiers. Finish them before snapshotting transfer
    # bytes: verify_library places private scratch files beside projects.
    probe = ('import json,sys; from workledger.library_migration import verify_library; '
             'from workledger.native_continuation import inspect_pending; '
             'print(json.dumps({"library":verify_library(sys.argv[1],sys.stdin.read()),'
             '"pending":inspect_pending(sys.argv[2])}))')
    checked = subprocess.run([str(python), '-I', '-c', probe, str(transfer/'projects'), str(transfer)],
                             input=(operator/'qa-passphrase').read_text(), cwd=operator, env=env,
                             capture_output=True, text=True, timeout=45, check=True)
    values = json.loads(checked.stdout)
    assert values['library']['recipient_workspaces'] == 2 and values['pending']['target'] == target
    review = Path(tempfile.mkdtemp(prefix='offline-review-', dir=operator))
    oracle = Path(__file__).with_name('verify_delivery.py')
    delivered = subprocess.run([str(python), '-I', str(oracle), str(transfer), '--passphrase-file',
                               str(operator/'qa-passphrase')], cwd=operator, env=env,
                              capture_output=True, text=True, timeout=45, check=True)
    (review/'delivery.log').write_text(delivered.stdout)
    before = tree(transfer)
    sys.path.insert(0, str(args.pty_driver.parent))
    from qa_clean_migrate_continue import terminal
    code, text = terminal(operator/'bin/owl', env, operator, [
        ('Choose:', '7'), ('Prepared continuation or migration folder:', str(transfer)),
        ('Run native '+target+' model now?', 'no')], transcript_path=review/'saved-task.log')
    assert code == 0 and 'Verified pending task for '+target in text
    assert 'backup passphrase' not in text and tree(transfer) == before
    copied = review/'tampered-continuation'
    shutil.copytree(transfer/'continuation', copied)
    changed_file = copied/'run/workspace/workledger/native_continuation.py'
    changed_file.write_bytes(changed_file.read_bytes()+b'\n# isolated QA edit\n')
    modified = tree(copied)
    refused = subprocess.run([str(operator/'bin/owl'), 'continue', 'pending', str(copied)],
                             cwd=operator, env=env, capture_output=True, text=True, timeout=30)
    (review/'tamper.log').write_text(refused.stdout+refused.stderr)
    assert refused.returncode == 2
    assert 'pending workspace changed: 1 changed, 0 added; prepare a fresh continuation' in refused.stdout+refused.stderr
    assert tree(copied) == modified and not (copied/'run/evidence').exists()
    assert tree(transfer) == before and not (run/'evidence').exists()
    assert tree(Path(state['project'])) == state['project_hashes']
    assert sha(Path(state['native_store'])) == state['native_store_sha256']
    report = transfer/'MIGRATION_REPORT.txt'
    assert report.stat().st_mode & 0o777 == 0o600 and str(run/'workspace') in report.read_text()
    result = {'status': 'PREPARED_NO_INFERENCE', 'target': target, 'runtime': runtime,
              'installed_wizard': True, 'installed_payload_files': len(payload),
              'automatic_source_discovery': kind['auto_source'], 'source': 'preserved real OpenCode',
              'delivery_oracle': json.loads(delivered.stdout), 'saved_task_inspected': True,
              'passphrase_prompted_again': False, 'modified_copy_refused_exit_code': 2,
              'user_edit_preserved': True, 'source_and_native_store_unchanged': True,
              'transfer_bytes_unchanged': True, 'private_report_has_actual_workspace': True,
              'omitted_source_files': sorted(set(state['project_hashes'])-imported),
              'provider_call_attempted': False, 'model_calls': 0,
              'task_completion_verified': False, 'native_session_resumed': False}
    (operator/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', help='Authorize real free-model OpenCode invocations')
    parser.add_argument('--phase', choices=('source', 'handoff', 'verify'), required=True)
    parser.add_argument('--attempt', default='operator', help='New recipient attempt label; existing labels are refused')
    parser.add_argument('--auto-source', action='store_true', help='Exercise discovery and project selection instead of a manual source folder')
    parser.add_argument('--prepare-only', action='store_true', help='Prepare and inspect saved tasks without invoking a model')
    parser.add_argument('--target', choices=('gemini', 'hermes'), help='Deferred task recipient (default Gemini); requires --prepare-only')
    parser.add_argument('--root', type=Path, required=True, help='New private attempt path')
    parser.add_argument('--delivery', type=Path, required=True, help='Candidate wheel + installer + Linux wheelhouse')
    parser.add_argument('--original-sdist', type=Path, required=True, help='Preserved original pre-fix RC1 task source')
    parser.add_argument('--pty-driver', type=Path, required=True, help='tests/qa_clean_migrate_continue.py')
    args = parser.parse_args()
    if args.prepare_only and (args.live or args.phase == 'source'):
        parser.error('--prepare-only cannot authorize inference or regenerate source history')
    if args.target and not args.prepare_only:
        parser.error('--target requires --prepare-only')
    if args.auto_source and args.phase == 'source':
        parser.error('--auto-source applies only to handoff/verify of an existing genuine source')
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,47}', args.attempt):
        parser.error('attempt must be a literal short lowercase label')
    if not args.live and not args.prepare_only and args.phase != 'verify':
        parser.error('explicit --live required; no provider call attempted')
    if sys.platform != 'linux' or os.geteuid() == 0:
        parser.error('run as an ordinary user in a disposable Linux environment')
    for name in ('root', 'delivery', 'original_sdist', 'pty_driver'):
        setattr(args, name, getattr(args, name).resolve())
    {'source': source, 'handoff': handoff, 'verify': verify}[args.phase](args)


if __name__ == '__main__':
    main()
