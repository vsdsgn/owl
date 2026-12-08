"""Explicit local test-key replacement; no credential discovery or inference."""
import os
from pathlib import Path
import stat
import time

from .openrouter_budget import capped_key
from workledger.openrouter_probe import KEY_ENDPOINT, https_json


def store_verified_key(directory, key, transport=https_json):
    root = Path(directory)
    info = root.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077):
        raise ValueError('private ordinary owner directory required')
    if (not isinstance(key, str) or not key.startswith('sk-or-') or len(key) < 20
            or len(key) > 512 or any(c.isspace() for c in key)):
        raise ValueError('invalid key format')
    active = root / 'openrouter-test-20261208.key'
    replaced = active.exists() or active.is_symlink()
    if replaced:
        old = active.lstat()
        if (not stat.S_ISREG(old.st_mode) or old.st_uid != os.getuid()
                or old.st_mode & 0o077 or old.st_nlink != 1):
            raise ValueError('existing key file is unsafe')
    metadata = capped_key(transport('GET', KEY_ENDPOINT, key))
    nonce = str(time.time_ns())
    candidate = root / ('openrouter-candidate-' + nonce + '.key')
    fd = os.open(candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'w') as file:
        file.write(key); file.flush(); os.fsync(file.fileno())
    if replaced:
        os.link(active, root / ('openrouter-previous-' + nonce + '.key'), follow_symlinks=False)
    os.replace(candidate, active)
    directory_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try: os.fsync(directory_fd)
    finally: os.close(directory_fd)
    return {**metadata, 'replaced': replaced, 'backup_created': replaced}
