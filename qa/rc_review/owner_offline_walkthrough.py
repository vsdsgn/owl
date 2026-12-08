"""Agent-operated owner task on a fresh clone; explicitly not human acceptance."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import zipfile


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--root', type=Path, required=True)
    cli.add_argument('--package', type=Path, required=True)
    args = cli.parse_args()
    sys.path.insert(0, str(args.package/'tests'))
    from qa_clean_migrate_continue import terminal, hashes, require_runtime
    runtime = require_runtime('3.12', 'x86_64', native_linux_x86_64=True)
    assert os.getuid() == 1000
    source = Path('/tmp/qa-fixed/live-native/sources/OWL')
    db = Path('/tmp/qa-fixed/live-native/source-profile/data/opencode/opencode.db')
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    original = hashes(source), sha(db)
    assert not Path('/work/app').exists() and not Path('/work/config').exists()
    assert not any(shutil.which(n) for n in ('codex', 'claude', 'gemini', 'opencode', 'hermes'))
    root = args.root.resolve(); root.mkdir(mode=0o700)
    (root/'task-seen.md').write_text(Path('/work/TASK_RU.md').read_text())
    env = dict(os.environ)
    for label, command in [('checksums', ['sha256sum', '-c', 'SHA256SUMS']),
                           ('install', ['sh', './install.sh'])]:
        with (root/(label+'.log')).open('w') as log:
            subprocess.run(command, cwd='/delivery/owl', env=env, stdout=log, stderr=log,
                           check=True, timeout=180)
    python = '/work/app/venv/bin/python'; owl = Path('/work/bin/owl')
    lib = Path(subprocess.check_output([python, '-I', '-c',
        'import sysconfig;print(sysconfig.get_path("purelib"))'], text=True).strip())
    wheel, = Path('/delivery/owl').glob('*.whl')
    with zipfile.ZipFile(wheel) as z:
        payload = [n for n in z.namelist() if n.startswith('workledger/') and not n.endswith('/')]
        assert all((lib/n).read_bytes() == z.read(n) for n in payload)
    password = secrets.token_urlsafe(32)
    secret = root/'qa-passphrase'; secret.write_text(password); secret.chmod(0o400)
    goal = 'Prepare continuation using the existing project history'
    plan = [('Choose:', '6'), ('Source numbers', 'auto'), ('Detected project numbers', '1'),
            ('Recipient numbers', '3'), ('Type YES:', 'YES'),
            ('New local OWL backup passphrase', password), ('Repeat local backup passphrase', password),
            ('What should the new agent do?', goal), ('Type YES:', 'no')]
    code, text = terminal(owl, env, Path('/work'), plan, transcript_path=root/'migration.log')
    assert code == 0 and password not in text and 'Prepared without a model call' in text
    transfer, = Path('/work/config/transfers').glob('run-*')
    before = hashes(transfer)
    code, text = terminal(owl, env, Path('/work'), [('Choose:', '7'),
        ('Prepared continuation or migration folder:', str(transfer)),
        ('Run native gemini model now?', 'no')], transcript_path=root/'saved-task.log')
    assert code == 0 and password not in text and 'OWL backup passphrase' not in text
    assert hashes(transfer) == before and not (transfer/'continuation/run/evidence').exists()
    sealed, = (transfer/'projects/backups').glob('*.owlsealed')
    code, text = terminal(owl, env, Path('/work'), [('Choose:', '9'),
        ('Encrypted OWL backup', str(sealed)), ('Prepare saved task for:', '3'),
        ('What should the recovered agent do?', goal), ('Type YES:', 'YES'),
        ('OWL backup passphrase (hidden):', password)], transcript_path=root/'recovery.log')
    assert code == 0 and password not in text
    recovery, = [p for p in Path('/work/config/transfers').glob('run-*') if p != transfer]
    assert hashes(transfer) == before
    assert hashes(transfer/'continuation/run/workspace') == hashes(recovery/'continuation/workspace')
    assert not (recovery/'continuation/evidence').exists()
    before_recovery = hashes(recovery)
    code, text = terminal(owl, env, Path('/work'), [('Choose:', '7'),
        ('Prepared continuation or migration folder:', str(recovery)),
        ('Run native gemini model now?', 'no')], transcript_path=root/'recovered-task.log')
    assert code == 0 and password not in text and 'OWL backup passphrase' not in text
    assert hashes(recovery) == before_recovery and hashes(transfer) == before
    oracles = {}
    commands = {
        'migration': [python, '-I', str(Path(__file__).with_name('verify_delivery.py')),
                      str(transfer), '--passphrase-file', str(secret)],
        'recovery': [python, '-I', str(Path(__file__).with_name('recovery_oracle.py')),
                     '--sealed', str(sealed), '--recovery', str(recovery),
                     '--passphrase-file', str(secret), '--target', 'gemini'],
    }
    for label, command in commands.items():
        checked = subprocess.run(command, cwd='/work', env=env, capture_output=True, text=True,
                                 check=True, timeout=45)
        oracles[label] = json.loads(checked.stdout)
    counts = oracles['recovery']['loss_report']['recorded_counts']
    from recovery_oracle import check_loss_text
    check_loss_text(counts, (root/'migration.log').read_text(),
                    before_prompt='Start a native model with this project and history?')
    check_loss_text(counts, (transfer/'MIGRATION_REPORT.txt').read_text())
    for label in ('saved-task', 'recovered-task'):
        check_loss_text(counts, (root/(label+'.log')).read_text(),
                        before_prompt='Run native gemini model now?')
    assert original == (hashes(source), sha(db))
    assert require_runtime('3.12', 'x86_64', native_linux_x86_64=True) == runtime
    result = {'date': '2026-11-25', 'actor': 'AI_AGENT_WITH_IMPLEMENTATION_KNOWLEDGE',
              'status': 'PASS_TECHNICAL_NO_INFERENCE', 'human_usability': 'NOT_RUN',
              'runtime': runtime, 'installed_payload_files': len(payload),
              'automatic_source_discovery': True, 'fresh_owl_processes': 4,
              'saved_without_second_password': True, 'original_preparation_unchanged': True,
              'restored_workspace_matches_original': True, 'source_project_and_database_unchanged': True,
              'migration_report_mode': oct((transfer/'MIGRATION_REPORT.txt').stat().st_mode & 0o777),
              'oracles': oracles, 'model_calls': 0, 'hosted_ci_started': False,
              'native_session_restoration': False, 'live_task_completion': 'NOT_TESTED_BY_DESIGN',
              'private_log_sha256': {p.name: sha(p) for p in root.glob('*.log')}}
    (root/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
