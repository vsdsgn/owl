"""Real process-tree timeout checks without assumptions about Python startup speed."""
from contextlib import contextmanager
import os
import select
import signal
import subprocess
import sys
import time


@contextmanager
def ready_wrapper(root):
    """Wait for an ignoring child before starting the runner's timeout clock.

    The child holds a FIFO writer open while sleeping. EOF on the reader proves
    it died, including when its wrapper has already exited. No model or network.
    """
    fifo = root / 'child-liveness'
    os.mkfifo(fifo, 0o600)
    reader = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
    child = ('import os,signal,time; '
             'signal.signal(signal.SIGTERM,signal.SIG_IGN); '
             f'fd=os.open({str(fifo)!r},os.O_WRONLY); '
             'os.write(fd,b"ready"); time.sleep(60)')
    wrapper = ('import subprocess,sys,time; '
               f'subprocess.Popen([sys.executable,"-c",{child!r}]); time.sleep(60)')
    real_popen = subprocess.Popen
    processes = []

    def spawn_ready(*args, **kwargs):
        process = real_popen(*args, **kwargs)
        processes.append(process)
        deadline = time.monotonic() + 15
        received = b''
        while received != b'ready':
            if process.poll() is not None or time.monotonic() >= deadline:
                raise AssertionError('timeout fixture child did not become ready')
            readable, _, _ = select.select([reader], [], [], 0.05)
            if readable:
                received += os.read(reader, 5 - len(received))
            if not received:
                time.sleep(0.01)  # No writer yet: an empty FIFO reports EOF.
        return process

    try:
        yield [sys.executable, '-c', wrapper], spawn_ready, reader
    finally:
        for process in processes:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
        os.close(reader)
