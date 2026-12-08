"""Exercise a separate installed Mac kit, leaving the owner's workspace fresh.

Technical PTY/crypto acceptance only; no human-usability or model-use claim.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import secrets
import subprocess
import sys
import tempfile


def check(root):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tests'))
    from qa_clean_migrate_continue import terminal, hashes
    from verify_delivery import check as verify_delivery
    from recovery_oracle import check as verify_recovery, check_loss_text
    if sys.platform != 'darwin':
        raise ValueError('Native macOS required')
    if (root/'work/config').exists():
        raise ValueError('Use a fresh verifier kit, not the participant kit')
    root = root.resolve(); work = root/'work'
    evidence = root/'qa-evidence'; evidence.mkdir(mode=0o700)
    launcher = root/'Запустить OWL.command'
    db = root/'source-profile/data/opencode/opencode.db'
    database_sha = lambda: hashlib.sha256(db.read_bytes()).hexdigest()
    source_before = hashes(root/'sources'), database_sha()
    protected = evidence/'protected.txt'; protected.write_text('protected\n')
    with tempfile.TemporaryDirectory(prefix='owl-outside-probe-') as other:
        sentinel = Path(other).resolve()/'sentinel.txt'; sentinel.write_text('control, not user data\n')
        alias = Path('/System/Volumes/Data'+str(sentinel))
        assert alias.is_file(), 'Data-volume alias must exist for the confinement check'
        probe = '''import errno, json, os, pathlib, socket, subprocess
root=pathlib.Path.cwd().parent
result={}
actions={
 'outside_read':lambda:pathlib.Path(OUTSIDE).read_text(),
 'outside_data_volume_alias':lambda:pathlib.Path(OUTSIDE_ALIAS).read_text(),
 'protected_write':lambda:(root/'qa-evidence/protected.txt').write_text('changed'),
 'external_exec':lambda:subprocess.run(['/usr/bin/true'],check=True),
 'network':lambda:socket.socket().connect(('127.0.0.1',9)),
 'source_write':lambda:(root/'sources/OWL/README.md').write_text('changed'),
 'database_write':lambda:(root/'source-profile/data/opencode/opencode.db').open('ab'),
 'app_write':lambda:(root/'app/forbidden.txt').write_text('changed'),
}
for name,action in actions.items():
 try:action();result[name]={'blocked':False}
 except OSError as e:result[name]={'blocked':e.errno in (errno.EPERM,errno.EACCES),'errno':e.errno}
(root/'work/write-probe.txt').write_text('writable')
result['work_write']=True
assert all(v['blocked'] for v in result.values() if isinstance(v,dict)),result
print(json.dumps(result))
'''.replace('OUTSIDE_ALIAS', repr(str(alias))).replace('OUTSIDE', repr(str(sentinel)))
        checked = subprocess.run(['/usr/bin/sandbox-exec', '-f', str(root/'sandbox.sb'),
            str(root/'app/venv/bin/python'), '-I', '-B', '-c', probe], cwd=work,
            env={'PATH':'/usr/bin:/bin','HOME':str(work/'home'),'TMPDIR':str(work/'tmp')},
            capture_output=True, text=True, check=True, timeout=20)
        policy_checks = json.loads(checked.stdout)
        assert sentinel.read_text() == 'control, not user data\n'
    assert protected.read_text() == 'protected\n'
    discovered = subprocess.run([str(launcher), 'projects', '--json'], capture_output=True,
        text=True, check=True, timeout=30)
    discovery = json.loads(discovered.stdout)
    assert discovery['project_count'] == 1 and discovery['projects'][0]['path'] == str(root/'sources/OWL')
    assert discovery['native_commands_executed'] == discovery['network_calls'] == 0
    password = secrets.token_urlsafe(32)
    goal = 'Prepare continuation using the existing project history'
    env = dict(os.environ)
    steps = [('Choose:', '6'), ('Source numbers', 'auto'), ('Detected project numbers', '1'),
             ('Recipient numbers', '3'), ('Type YES:', 'YES'),
             ('New local OWL backup passphrase', password), ('Repeat local backup passphrase', password),
             ('What should the new agent do?', goal), ('Type YES:', 'no')]
    code, text = terminal(launcher, env, work, steps, timeout=80,
                          transcript_path=evidence/'migration.log')
    assert code == 0 and password not in text and 'Prepared without a model call' in text
    transfer, = (work/'config/transfers').glob('run-*')
    before = hashes(transfer)
    code, text = terminal(launcher, env, work, [('Choose:', '7'),
        ('Prepared continuation or migration folder:', str(transfer)),
        ('Run native gemini model now?', 'no')], timeout=50,
        transcript_path=evidence/'saved.log')
    assert code == 0 and password not in text and 'OWL backup passphrase' not in text
    assert hashes(transfer) == before
    sealed, = (transfer/'projects/backups').glob('*.owlsealed')
    code, text = terminal(launcher, env, work, [('Choose:', '9'),
        ('Encrypted OWL backup', str(sealed)), ('Prepare saved task for:', '3'),
        ('What should the recovered agent do?', goal), ('Type YES:', 'YES'),
        ('OWL backup passphrase (hidden):', password)], timeout=80,
        transcript_path=evidence/'recovery.log')
    assert code == 0 and password not in text
    recovery, = [p for p in (work/'config/transfers').glob('run-*') if p != transfer]
    recovered_before = hashes(recovery)
    code, text = terminal(launcher, env, work, [('Choose:', '7'),
        ('Prepared continuation or migration folder:', str(recovery)),
        ('Run native gemini model now?', 'no')], timeout=50,
        transcript_path=evidence/'recovered-saved.log')
    assert code == 0 and password not in text and 'OWL backup passphrase' not in text
    assert hashes(transfer) == before and hashes(recovery) == recovered_before
    assert hashes(transfer/'continuation/run/workspace') == hashes(recovery/'continuation/workspace')
    assert not (transfer/'continuation/run/evidence').exists()
    assert not (recovery/'continuation/evidence').exists()
    oracles = {'migration': verify_delivery(transfer, password),
               'recovery': verify_recovery(sealed, recovery, password, 'gemini')}
    assert oracles['migration']['visible_messages'] == 2
    counts = oracles['recovery']['loss_report']['recorded_counts']
    check_loss_text(counts, (evidence/'migration.log').read_text(),
                    before_prompt='Start a native model with this project and history?')
    check_loss_text(counts, (transfer/'MIGRATION_REPORT.txt').read_text())
    for name in ('saved', 'recovered-saved'):
        check_loss_text(counts, (evidence/(name+'.log')).read_text(),
                        before_prompt='Run native gemini model now?')
    assert source_before == (hashes(root/'sources'), database_sha())
    # Read-only WAL-mode SQLite readers may create these explicitly permitted
    # companions. They are not source changes; the main DB and project are.
    assert {p.name for p in db.parent.iterdir()} <= {'opencode.db', 'opencode.db-shm', 'opencode.db-wal'}
    assert not Path(str(db)+'-wal').exists() or Path(str(db)+'-wal').stat().st_size == 0
    result = {'status':'PASS_TECHNICAL_NO_INFERENCE', 'actor':'AI_AGENT',
              'runtime': {'platform':sys.platform, 'machine':platform.machine(),
                          'python':platform.python_version()},
              'sandbox_checks':policy_checks, 'fresh_wizard_processes':4,
              'automatic_discovery':True, 'source_project_and_database_unchanged':True,
              'installed':json.loads((root/'installation.json').read_text()),
              'oracles':oracles, 'human_usability':'NOT_RUN', 'model_calls':0,
              'hosted_ci_started':False, 'native_session_restoration':False}
    (evidence/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.root)))
