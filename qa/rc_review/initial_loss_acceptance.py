"""Installed first-run loss disclosure; reuse cold backup QA, never run a model."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import zipfile

from recovery_oracle import check_loss_text


def archive_counts(archive):
    import io
    with zipfile.ZipFile(archive) as outer:
        manifest = json.loads(outer.read('manifest.json'))
        with zipfile.ZipFile(io.BytesIO(outer.read('project.owlproject'))) as project:
            excluded = json.loads(project.read('files/OWL_EXPORT_MANIFEST.json'))['excluded_counts']
    return {
        'Unsupported/private/ignored project entries': excluded['unsupported_or_ignored'],
        'Linked or special project entries': excluded['symlink_or_special'],
        'History redactions': sum(s['redactions'] for s in manifest['sessions']),
        'Omitted history records or blocks': sum(s['omitted_count'] for s in manifest['sessions']),
        'Unexported compressed Codex sessions': manifest['unexported_compressed_codex_sessions'],
        'Other unexported sessions': manifest['unexported_other_sessions'],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('root', 'delivery', 'sealed', 'passphrase-file', 'pty-driver'):
        parser.add_argument('--'+name, type=Path, required=True)
    parser.add_argument('--require-native-linux-x86_64', action='store_true')
    args = parser.parse_args()
    # Existing QA enforces native preflight before password access or installation.
    subprocess.run([sys.executable, str(Path(__file__).with_name('backup_recovery_acceptance.py')),
                    *sys.argv[1:]], check=True, timeout=420, stdout=subprocess.DEVNULL)
    sys.path.insert(0, str(args.pty_driver.resolve().parent))
    from qa_clean_migrate_continue import environment, terminal, hashes, fixture, steps, require_runtime
    root = args.root.resolve(); work = root/'work'; owl = root/'bin/owl'
    base = json.loads((root/'result.json').read_text()); runtime = base['runtime']
    reference, = (root/'gemini/config/transfers').glob('run-*')
    archive = reference/'source.owltransfer'; before_archive = archive.read_bytes()
    counts = base['runs'][0]['oracle']['loss_report']['recorded_counts']
    case = root/'initial-archive'; case.mkdir(mode=0o700)
    home = case/'home'; home.mkdir(mode=0o700)
    env = dict(environment(root, home), OWL_CONFIG_HOME=str(case/'config'))
    code, text = terminal(owl, env, work, [('Choose:', '4'),
        ('Project folder OR OWL .owltransfer archive:', str(archive)),
        ('Continue in which native agent?', '3'),
        ('What should the new agent do?', 'Continue the task described in the backup'),
        ('Type YES:', 'YES'), ('Run native gemini model now?', 'no')],
        transcript_path=case/'terminal.log')
    assert code == 0
    check_loss_text(counts, text, before_prompt='Run native gemini model now?')
    prepared, = (case/'config/transfers').glob('run-*')
    # Reference workspace already passed the separate authenticated source/history oracle.
    assert hashes(prepared/'workspace') == hashes(reference/'continuation/workspace')
    assert archive.read_bytes() == before_archive and not (prepared/'evidence').exists()
    case = root/'initial-migration'; case.mkdir(mode=0o700)
    home, parent, marker = fixture(case)
    env = dict(environment(root, home), OWL_CONFIG_HOME=str(case/'config'))
    before = (hashes(parent), hashes(home))
    plan = steps(parent, agent='gemini')[:10]+[('Type YES:', 'no')]
    code, text = terminal(owl, env, work, plan, transcript_path=case/'terminal.log')
    assert code == 0 and marker not in text
    transfer, = (case/'config/transfers').glob('run-*')
    counts_fixture = archive_counts(transfer/'continuation/source.owltransfer')
    check_loss_text(counts_fixture, text,
                    before_prompt='Start a native model with this project and history?')
    report = transfer/'MIGRATION_REPORT.txt'
    assert report.stat().st_mode & 0o777 == 0o600
    check_loss_text(counts_fixture, report.read_text())
    assert str(transfer/'continuation/run/workspace') in report.read_text()
    assert not (transfer/'continuation/run/evidence').exists()
    assert before == (hashes(parent), hashes(home))
    final = (require_runtime('3.12', 'x86_64', native_linux_x86_64=True)
             if args.require_native_linux_x86_64 else require_runtime())
    assert final == runtime
    base['initial_archive'] = {'status': 'PASS_NO_INFERENCE',
        'recorded_counts': counts, 'source': 'retained genuine Codex backup',
        'workspace_matches_independently_verified_reference': True,
        'losses_before_model_approval': True, 'archive_unchanged': True}
    base['initial_migration'] = {'status': 'PASS_NO_INFERENCE',
        'source': 'explicit synthetic native-history fixture', 'recorded_counts': counts_fixture,
        'report_mode': '0600', 'report_matches_archive': True,
        'losses_before_model_approval': True, 'source_unchanged': True,
        'receiving_client_invoked': False}
    (root/'result.json').write_text(json.dumps(base, indent=2)+'\n')
    print(json.dumps({'status': base['status'], 'initial_archive': base['initial_archive'],
                      'initial_migration': base['initial_migration']}))


if __name__ == '__main__':
    main()
