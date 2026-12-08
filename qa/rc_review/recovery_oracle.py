"""Independent sealed-backup/task comparison; no OWL imports or model calls."""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import struct
import stat
import zipfile

def check_loss_text(counts, text, *, before_prompt=None):
    """Require each archive-derived counter once, before any execution prompt."""
    rows = text.splitlines()
    for label, value in counts.items():
        wanted = '  '+label+': '+str(value)
        assert [row for row in rows if row.lstrip().startswith(label+':')] == [wanted]
        if before_prompt is not None:
            assert text.index(wanted) < text.index(before_prompt)
    assert 'zero does not mean lossless' in text and 'no source rescan' in text


def check_loss_report(recovery, manifest, project):
    """Compare private operator output with authenticated nested metadata."""
    with zipfile.ZipFile(io.BytesIO(project)) as archive:
        excluded = json.loads(archive.read('files/OWL_EXPORT_MANIFEST.json'))['excluded_counts']
    assert set(excluded) == {'unsupported_or_ignored', 'symlink_or_special'}
    counts = {
        'Unsupported/private/ignored project entries': excluded['unsupported_or_ignored'],
        'Linked or special project entries': excluded['symlink_or_special'],
        'History redactions': sum(s['redactions'] for s in manifest['sessions']),
        'Omitted history records or blocks': sum(s['omitted_count'] for s in manifest['sessions']),
        'Unexported compressed Codex sessions': manifest['unexported_compressed_codex_sessions'],
        'Other unexported sessions': manifest['unexported_other_sessions'],
    }
    assert all(type(value) is int and value >= 0 for value in counts.values())
    report = recovery/'RECOVERY_REPORT.txt'; info = report.lstat()
    assert stat.S_ISREG(info.st_mode) and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1
    text = report.read_text()
    check_loss_text(counts, text)
    assert str(recovery/'continuation/workspace') in text
    return {'recorded_counts': counts, 'private_report_matches_archive': True,
            'report_mode': '0600', 'workspace_path_present': True,
            'report_sha256': hashlib.sha256(report.read_bytes()).hexdigest()}


def check(backup, recovery, password, target):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    data = backup.read_bytes(); magic = b'OWLSEALED\x01'
    assert data.startswith(magic)
    width = struct.unpack('>I', data[len(magic):len(magic)+4])[0]
    assert 0 < width <= 4096
    end = len(magic)+4+width; h = json.loads(data[len(magic)+4:end])
    assert (h['cipher'], h['n'], h['r'], h['p']) == ('AES-256-GCM', 32768, 8, 1)
    key = Scrypt(salt=base64.b64decode(h['salt']), length=32, n=32768, r=8, p=1).derive(password.encode())
    plain = AESGCM(key).decrypt(base64.b64decode(h['nonce']), data[end:], data[:end])
    assert (recovery/'source.owltransfer').read_bytes() == plain
    histories = []
    with zipfile.ZipFile(io.BytesIO(plain)) as outer:
        assert outer.testzip() is None
        manifest = json.loads(outer.read('manifest.json')); ready = json.loads(outer.read('READY.json'))
        for name, wanted in ready['files'].items():
            assert hashlib.sha256(outer.read(name)).hexdigest() == wanted
        project = outer.read('project.owlproject')
        assert hashlib.sha256(project).hexdigest() == manifest['project_sha256']
        for item in manifest['sessions']:
            packed = outer.read(item['path'])
            assert hashlib.sha256(packed).hexdigest() == item['sha256']
            with zipfile.ZipFile(io.BytesIO(packed)) as archive:
                assert archive.testzip() is None
                bundle = json.loads(archive.read('bundle-manifest.json'))
                context = archive.read(bundle['context']['path'])
                assert hashlib.sha256(context).hexdigest() == bundle['context']['sha256']
                histories.append(json.loads(context)['messages'])
    workspace = recovery/'continuation/workspace'
    context = json.loads((workspace/'OWL_HANDOFF_CONTEXT.json').read_text())
    assert [s['messages'] for s in context['history']] == histories
    exact = prefixes = 0
    entry = {'codex': 'AGENTS.md', 'claude': 'CLAUDE.md', 'gemini': 'GEMINI.md',
             'opencode': 'AGENTS.md', 'hermes': 'AGENTS.md'}[target]
    with zipfile.ZipFile(io.BytesIO(project)) as archive:
        assert archive.testzip() is None
        for item in json.loads(archive.read('manifest.json'))['files']:
            name = item['path']; assert not Path(name).is_absolute() and '..' not in Path(name).parts
            original = archive.read('files/'+name)
            assert hashlib.sha256(original).hexdigest() == item['sha256']
            actual = (workspace/('OWL_ORIGINAL_AGENT_INSTRUCTIONS.md' if name == entry else name)).read_bytes()
            if actual == original:
                exact += 1
            else:
                assert name == entry and actual.startswith(original)
                assert b'OWL_PROJECT_HISTORY.json' in actual[len(original):]
                prefixes += 1
    return {'status': 'PASS', 'exact_source_files': exact, 'instruction_prefixes_preserved': prefixes,
            'history_sessions': len(histories), 'visible_messages': sum(map(len, histories)),
            'authenticated_archive_exact': True, 'canonical_history_exact': True,
            'owl_imports': False, 'loss_report': check_loss_report(recovery, manifest, project)}


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--sealed', type=Path, required=True)
    cli.add_argument('--recovery', type=Path, required=True)
    cli.add_argument('--passphrase-file', type=Path, required=True)
    cli.add_argument('--target', required=True)
    args = cli.parse_args()
    print(json.dumps(check(args.sealed, args.recovery, args.passphrase_file.read_text(), args.target)))
