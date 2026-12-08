"""Single-writer Linux lock for journal state transitions."""
import fcntl
import os
from contextlib import contextmanager
from pathlib import Path

@contextmanager
def journal_lock(path):
    target = Path(str(path) + ".lock")
    # The lock persists between executions; flock itself is released on crash.
    fd = os.open(target, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("journal already has an active worker")
        try:
            yield
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
    finally:
        os.close(fd)
