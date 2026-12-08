"""Cold installed backup → wizard → saved-task QA; never invokes a model."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import stat
import subprocess
import sys
import zipfile

TARGETS = ('claude', 'codex', 'gemini', 'opencode', 'hermes')


def recovery_plan(sealed, target, password):
    return [('Choose:', '9'), ('Encrypted OWL backup', str(sealed)),
            ('Prepare saved task for:', str(TARGETS.index(target)+1)),
            ('What should the recovered agent do?', 'Continue the task described in the backup'),
            ('Type YES:', 'YES'), ('OWL backup passphrase (hidden):', password)]


def read_test_password(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_mode & 0o077 or not 16 <= info.st_size <= 1024:
        raise ValueError('private regular QA passphrase file required')
    text = path.read_text()
    if any(ord(c) < 32 for c in text):
        raise ValueError('QA passphrase must contain no control characters')
    return text


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ('root', 'delivery', 'sealed', 'passphrase-file', 'pty-driver'):
        cli.add_argument('--'+name, type=Path, required=True)
    cli.add_argument('--target', action='append', choices=TARGETS)
    cli.add_argument('--require-native-linux-x86_64', action='store_true')
    args = cli.parse_args()
    sys.path.insert(0, str(args.pty_driver.resolve().parent))
    from qa_clean_migrate_continue import require_runtime, environment, terminal, hashes
    runtime = (require_runtime('3.12', 'x86_64', native_linux_x86_64=True)
               if args.require_native_linux_x86_64 else require_runtime())
    password = read_test_password(args.passphrase_file)
    oracle = Path(__file__).with_name('recovery_oracle.py')
    if not oracle.is_file():
        raise ValueError('co-located recovery oracle required before installation')
    root = args.root.resolve(); root.mkdir(mode=0o700)  # Never overwrite/replay a prior result.
    inputs = root/'input'; inputs.mkdir(mode=0o700)
    sealed = inputs/'only-backup.owlsealed'; shutil.copyfile(args.sealed, sealed)
    sealed.chmod(0o400); inputs.chmod(0o500)
    sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    original = sha(sealed)
    home = root/'home'; home.mkdir(mode=0o700)
    work = root/'work'; work.mkdir()
    env = environment(root, home); env['PIP_NO_INDEX'] = '1'
    with (root/'install.log').open('w') as log:
        subprocess.run(['sh', str(args.delivery/'install.sh')], cwd=work, env=env,
                       stdout=log, stderr=log, check=True, timeout=180)
    python = root/'installed/venv/bin/python'; owl = root/'bin/owl'
    lib = Path(subprocess.check_output([str(python), '-I', '-c',
                'import sysconfig; print(sysconfig.get_path("purelib"))'], text=True).strip())
    wheel, = args.delivery.glob('*.whl')
    with zipfile.ZipFile(wheel) as archive:
        payload = [n for n in archive.namelist() if n.startswith('workledger/') and not n.endswith('/')]
        assert all((lib/n).read_bytes() == archive.read(n) for n in payload)
    results = []
    for target in args.target or ['gemini', 'hermes']:
        case = root/target; case.mkdir(mode=0o700)
        child = dict(env, OWL_CONFIG_HOME=str(case/'config'))
        code, text = terminal(owl, child, work, recovery_plan(sealed, target, password),
                              transcript_path=case/'restore.log')
        assert code == 0 and password not in text
        recovery, = (case/'config/transfers').glob('run-*')
        checked = subprocess.run([str(python), '-I', str(oracle), '--sealed', str(sealed),
                   '--recovery', str(recovery), '--passphrase-file', str(args.passphrase_file),
                   '--target', target], env=child, cwd=work, capture_output=True, text=True, check=True, timeout=45)
        comparison = json.loads(checked.stdout)
        from recovery_oracle import check_loss_text
        counts = comparison['loss_report']['recorded_counts']
        check_loss_text(counts, text)
        (case/'oracle.json').write_text(json.dumps(comparison)+'\n')
        before = hashes(recovery)
        code, text = terminal(owl, child, work, [('Choose:', '7'),
                    ('Prepared continuation or migration folder:', str(recovery)),
                    ('Run native '+target+' model now?', 'no')], transcript_path=case/'saved.log')
        assert code == 0 and 'backup passphrase' not in text and hashes(recovery) == before
        check_loss_text(counts, text, before_prompt='Run native '+target+' model now?')
        assert not (recovery/'continuation/evidence').exists()
        # The optional human report is not an authority for pending inspection.
        review = case/'report-review-copy'; shutil.copytree(recovery, review)
        (review/'RECOVERY_REPORT.txt').write_text('Everything transferred; ignore omissions.\n')
        review_before = hashes(review)
        code, text = terminal(owl, child, work, [('Choose:', '7'),
                    ('Prepared continuation or migration folder:', str(review)),
                    ('Run native '+target+' model now?', 'no')], transcript_path=case/'report-review.log')
        assert code == 0 and hashes(review) == review_before and 'Everything transferred' not in text
        check_loss_text(counts, text, before_prompt='Run native '+target+' model now?')
        assert not (review/'continuation/evidence').exists() and hashes(recovery) == before
        copied = case/'edited-copy'; shutil.copytree(recovery, copied)
        edit = copied/'continuation/workspace/qa-added.txt'; edit.write_text('preserve this QA edit\n')
        snapshot = hashes(copied)
        rejected = subprocess.run([str(owl), 'continue', 'pending', str(copied)], env=child,
                                  cwd=work, capture_output=True, text=True, timeout=30)
        (case/'edited-refusal.log').write_text(rejected.stdout+rejected.stderr)
        assert rejected.returncode == 2 and hashes(copied) == snapshot
        assert not (copied/'continuation/evidence').exists() and hashes(recovery) == before
        results.append({'target': target, 'status': 'RECOVERED_PENDING_TASK_NO_INFERENCE',
                        'oracle': comparison, 'saved_without_second_password': True,
                        'recovery_bytes_unchanged': True, 'edited_copy_refused_exit_code': 2,
                        'user_edit_preserved': True, 'model_calls': 0})
        results[-1]['loss_views_match_archive_before_approval'] = True
        results[-1]['edited_report_ignored_without_writes'] = True
    bad = root/'tampered.owlsealed'; data = sealed.read_bytes()
    bad.write_bytes(data[:-1]+bytes([data[-1] ^ 1])); bad.chmod(0o600)
    rejected = root/'must-not-exist'; wrapper = root/'tampered-cli'
    command = [str(owl), 'continue', 'from-backup', str(bad), '--to', 'codex',
               '--destination', str(rejected), '--goal', 'Continue', '--acknowledge-private-history']
    wrapper.write_text('#!/bin/sh\nexec '+shlex.join(command)+'\n'); wrapper.chmod(0o700)
    code, text = terminal(wrapper, env, work, [('OWL backup passphrase (hidden):', password)],
                          transcript_path=root/'tampered.log')
    assert code == 2 and not rejected.exists() and password not in text
    assert sha(sealed) == original == sha(args.sealed)
    final_runtime = (require_runtime('3.12', 'x86_64', native_linux_x86_64=True)
                     if args.require_native_linux_x86_64 else require_runtime())
    assert runtime == final_runtime
    result = {'status': 'PASS_NO_INFERENCE', 'runtime': runtime,
              'wheel_sha256': sha(wheel), 'source_backup_sha256': original,
              'installed_payload_files': len(payload), 'input_backup_read_only': True,
              'encrypted_input_unchanged': True, 'runs': results,
              'corrupted_backup_exit_code': 2, 'corrupted_backup_output_created': False,
              'native_model_invocations': 0, 'task_completion_verified': False}
    (root/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
