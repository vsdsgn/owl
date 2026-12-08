"""Opt-in age public-key encryption for verified OWL route bundles.

Requires existing local age CLI; never generates or stores user keys.
Private identity stays on the operator's filesystem and is never logged.
"""
import os
import re
import shutil
import stat
import subprocess
import tempfile
from pathlib import Path

from .route_bundle import ARCHIVE_LIMIT, verify_bundle

RECIPIENT = re.compile(r'^age1[023456789acdefghjklmnpqrstuvwxyz]{30,110}$')
CIPHERTEXT_LIMIT = ARCHIVE_LIMIT + 64 * 1024


def _age():
    executable = shutil.which('age')
    if executable is None:
        raise RuntimeError('age executable missing; install audited age CLI')
    return executable


def _new_output(path):
    target = Path(path)
    if target.exists() or target.is_symlink():
        raise FileExistsError('refuse to overwrite destination')
    if target.parent.is_symlink():
        raise ValueError('symlink destination parent rejected')
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _regular_input(path, limit):
    file = Path(path)
    if file.is_symlink() or not file.is_file() or file.stat().st_size > limit:
        raise ValueError('expected bounded regular input')
    return file


def _run_age(arguments):
    try:
        subprocess.run([_age(), *arguments], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                       check=True, timeout=40)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as err:
        raise ValueError('age operation failed (no output published)') from None


def _temp_path(directory):
    fd, path = tempfile.mkstemp(prefix='.owl-route-age-', dir=directory)
    os.close(fd)
    os.chmod(path, 0o600)
    return Path(path)


def encrypt_bundle(bundle, destination, recipients):
    source = _regular_input(bundle, ARCHIVE_LIMIT)
    if (not isinstance(recipients, (list, tuple)) or
            not 1 <= len(recipients) <= 16 or
            any(not isinstance(r, str) or not RECIPIENT.fullmatch(r)
                for r in recipients) or len(set(recipients)) != len(recipients)):
        raise ValueError('provide 1-16 unique age1 public recipients')
    target = _new_output(destination)
    # Copy the explicitly selected source into a private immutable-in-practice
    # snapshot; verify and encrypt *the same bytes*, not a mutable path twice.
    temp = _temp_path(target.parent)
    snapshot = _temp_path(target.parent)
    try:
        with source.open('rb') as stream:
            content = stream.read(ARCHIVE_LIMIT + 1)
        if len(content) > ARCHIVE_LIMIT:
            raise ValueError('source exceeds archive limit')
        snapshot.write_bytes(content)
        snapshot.chmod(0o600)
        proof = verify_bundle(snapshot)
        args = ['--encrypt']
        for recipient in recipients:
            args.extend(['--recipient', recipient])
        args.extend(['--output', str(temp), str(snapshot)])
        _run_age(args)
        if temp.stat().st_size > CIPHERTEXT_LIMIT or temp.stat().st_size == 0:
            raise ValueError('ciphertext exceeds bound')
        os.link(temp, target)
    finally:
        temp.unlink(missing_ok=True)
        snapshot.unlink(missing_ok=True)
    return {'status': 'encrypted', 'format': 'age-x25519-v1',
            'recipients': len(recipients), 'source_messages': proof['messages'],
            'network_permitted': False, 'native_resume_verified': False}


def decrypt_bundle(ciphertext, destination, identity):
    source = _regular_input(ciphertext, CIPHERTEXT_LIMIT)
    private = _regular_input(identity, 64 * 1024)
    if private.stat().st_mode & 0o077:
        raise ValueError('age identity file must be owner-only')
    target = _new_output(destination)
    temp = _temp_path(target.parent)
    try:
        _run_age(['--decrypt', '--identity', str(private),
                  '--output', str(temp), str(source)])
        if temp.stat().st_size > ARCHIVE_LIMIT or temp.stat().st_size == 0:
            raise ValueError('decrypted archive size invalid')
        proof = verify_bundle(temp)
        os.link(temp, target)
    finally:
        temp.unlink(missing_ok=True)
    return {'status': 'decrypted_verified', 'format': 'owl-route-bundle-1',
            'source_messages': proof['messages'], 'network_permitted': False,
            'native_resume_verified': False}
