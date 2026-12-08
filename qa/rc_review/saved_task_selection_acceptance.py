"""Installed Mac catalog/PTY acceptance on copies of retained QA preparations.

No model flags. Reads only explicit fixture inputs, retains originals and records
technical evidence, not receiving-client or independent-human acceptance.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import stat
import subprocess
import sys
import zipfile

from mac_owner_setup import launcher, profile
from recovery_oracle import check as check_recovery, check_loss_text
from verify_delivery import check as check_delivery


def check(root, bundle, fixtures, passphrase_file):
    if sys.platform != 'darwin' or root.exists():
        raise ValueError('Use a new acceptance directory on macOS')
    meta = passphrase_file.lstat()
    if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1 or meta.st_mode & 0o077:
        raise ValueError('Private regular fixture passphrase file required')
    password = passphrase_file.read_text()
    if not 16 <= len(password) <= 256 or '\n' in password:
        raise ValueError('Invalid fixture passphrase')
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'tests'))
    from qa_clean_migrate_continue import terminal, hashes
    runs = sorted(p for p in fixtures.iterdir() if p.name.startswith('run-'))
    if len(runs) != 2 or any(p.is_symlink() for p in fixtures.rglob('*')):
        raise ValueError('Expected two ordinary retained QA preparations')
    original = hashes(fixtures)
    os.umask(0o077); root.mkdir(mode=0o700, parents=True)
    for name in ('home','tmp','native/codex','native/gemini','native/hermes','config/transfers'):
        (root/'work'/name).mkdir(parents=True, exist_ok=True)
    for run in runs:
        shutil.copytree(run, root/'work/config/transfers'/run.name)
    env = {'HOME':str(root/'work/home'), 'PATH':'/usr/bin:/bin',
           'TMPDIR':str(root/'work/tmp'), 'PIP_NO_INDEX':'1','PIP_CONFIG_FILE':'/dev/null',
           'OWL_PYTHON':sys.executable, 'OWL_INSTALL_ROOT':str(root/'app'),
           'OWL_BIN_DIR':str(root/'private-bin'), 'OWL_WHEELHOUSE':str(bundle/'wheelhouse')}
    with (root/'install.log').open('w') as log:
        subprocess.run(['/bin/sh',str(bundle/'install.sh')],env=env,stdout=log,stderr=log,
                       check=True, timeout=180)
    python = root/'app/venv/bin/python'
    lib = Path(subprocess.check_output([str(python),'-I','-c',
        'import sysconfig;print(sysconfig.get_path("purelib"))'],text=True).strip())
    wheel, = bundle.glob('*.whl')
    with zipfile.ZipFile(wheel) as archive:
        payload = [n for n in archive.namelist() if n.startswith('workledger/') and not n.endswith('/')]
        assert all((lib/n).read_bytes() == archive.read(n) for n in payload)
    (root/'sandbox.sb').write_text(profile(root,Path(sys._base_executable).resolve(),Path(sys.base_prefix).resolve()))
    start = root/'owl.command'; start.write_text(launcher(root)); start.chmod(0o700)
    # Demonstrate OS denial rather than infer it from missing client binaries.
    code = '''import errno,socket,subprocess,json
checks={}
for name,action in [('network',lambda:socket.socket().connect(('127.0.0.1',9))),
                    ('external_exec',lambda:subprocess.run(['/usr/bin/true'],check=True))]:
 try: action();checks[name]=False
 except OSError as exc: checks[name]=exc.errno in (errno.EPERM,errno.EACCES)
assert all(checks.values()),checks
print(json.dumps(checks))'''
    probe = subprocess.run(['/usr/bin/sandbox-exec','-f',str(root/'sandbox.sb'),str(python),
        '-I','-B','-c',code],cwd=root/'work',env=env,capture_output=True,text=True,check=True)
    def catalog():
        checked = subprocess.run([str(start),'continue','list','--json'],cwd=root/'work',
            capture_output=True,text=True,check=True,timeout=90)
        assert password not in checked.stdout
        return json.loads(checked.stdout)
    before = hashes(root/'work/config')
    report = catalog()
    assert len(report['tasks']) == 2 and report['scan_complete']
    assert all(t['target'] == 'gemini' and t['history_sessions'] == 1 for t in report['tasks'])
    migration, = [Path(t['directory']) for t in report['tasks'] if t['kind'] == 'migration']
    recovery, = [Path(t['directory']) for t in report['tasks'] if t['kind'] == 'recovery']
    sealed, = (migration/'projects/backups').glob('*.owlsealed')
    oracles = {'migration':check_delivery(migration,password),
               'recovery':check_recovery(fixtures/migration.name/'projects/backups'/sealed.name,
                                         fixtures/recovery.name,password,'gemini')}
    counts = oracles['recovery']['loss_report']['recorded_counts']
    assert oracles['migration']['visible_messages'] == oracles['recovery']['visible_messages'] == 2
    # The relocated human report retains its original path; check that report
    # at its original location, then compare the copied preparation bytes.
    for task in report['tasks']:
        assert hashes(Path(task['directory'])) == hashes(fixtures/task['name'])
    for number, task in enumerate(report['tasks'],1):
        output = root/f'selection-{number}.log'
        exit_code, text = terminal(start,os.environ,root/'work',
            [('Choose:','7'),('Prepared continuation or migration folder:',''),
             ('Saved task number',''+str(number)),('Run native gemini model now?','no')],
            timeout=90,transcript_path=output)
        assert exit_code == 0 and password not in text and 'OWL backup passphrase' not in text
        assert task['workspace'] in text
        check_loss_text(counts,text,before_prompt='Run native gemini model now?')
    assert before == hashes(root/'work/config')
    workspace = Path(report['tasks'][0]['workspace'])
    edit = workspace/'README.md'; changed = edit.read_bytes()+b'\nRetained QA user edit.\n'; edit.write_bytes(changed)
    rejected = catalog(); assert len(rejected['tasks']) == 1 and len(rejected['issues']) == 1
    explicit = subprocess.run([str(start),'continue','pending',report['tasks'][0]['directory']],
        capture_output=True,text=True,timeout=90)
    assert explicit.returncode == 2 and 'changed' in explicit.stderr and edit.read_bytes() == changed
    assert original == hashes(fixtures)
    assert not any((Path(t['destination'])/'evidence').exists() for t in report['tasks'])
    result = {'status':'PASS_INSTALLED_OFFLINE_CATALOG', 'runtime':{'python':platform.python_version(),
              'platform':sys.platform,'machine':platform.machine()}, 'installed_payload_files':len(payload),
              'source_commit':json.loads((bundle/'manifest.json').read_text())['source_commit'],
              'wheel_sha256':hashlib.sha256(wheel.read_bytes()).hexdigest(),
              'catalog_verified_tasks':2,'fresh_wizard_processes':2,'genuine_visible_messages':2,
              'oracles':oracles, 'recovery_oracle_scope':'Original retained fixture; copied preparation bytes compared separately',
              'sandbox_checks':json.loads(probe.stdout),
              'declined_selections_unchanged':True,'edited_preparation_omitted_and_refused':True,
              'edit_preserved':True,'original_fixture_trees_unchanged':True,
              'model_calls':0,'hosted_ci_started':False,'native_session_restoration':False,
              'independent_human_usability':'NOT_RUN','new_live_route':False}
    (root/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('root','bundle','fixtures','passphrase-file'):
        parser.add_argument('--'+name,type=Path,required=True)
    args = parser.parse_args()
    print(json.dumps(check(args.root.resolve(),args.bundle.resolve(),args.fixtures.resolve(),args.passphrase_file.resolve())))
