"""Outils partagés par les services de l'interface Portable."""
import contextlib
import fcntl
import sys
import os
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path

# Tout passe par des sockets locaux : sans ssl, http.client prend moins de mémoire.
sys.modules.setdefault('ssl', None)
import http.client  # noqa: E402  pylint: disable=wrong-import-position
if sys.modules['ssl'] is None:
    del sys.modules['ssl']

RUN = Path('/run/portable')
KVMD = '/run/kvmd/kvmd.sock'


class Refus(Exception):
    """Erreur à montrer telle quelle à l'utilisateur."""


def run(*args, data=None, timeout=30):
    return subprocess.run(args, input=data, text=True, capture_output=True, timeout=timeout, check=False)


def need(ok, message):
    if not ok:
        raise Refus(message)


# ===== Écriture sur la carte (système en lecture seule) =====

WRITE = threading.RLock()


def readonly():
    for line in Path('/proc/mounts').read_text().splitlines():
        fields = line.split()
        if fields[1] == '/':
            state = 'ro' in fields[3].split(',')
    return state


@contextlib.contextmanager
def writable():
    with WRITE, open(RUN / 'rw.lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        was_ro = readonly()
        if was_ro:
            need(run('rw').returncode == 0, "Impossible d'écrire sur la carte SD")
        try:
            yield
        finally:
            os.sync()
            for _ in range(10 if was_ro else 0):
                if run('ro').returncode == 0:
                    break
                time.sleep(1)


def write(path, text, mode=0o644):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.portable-')
    try:
        with os.fdopen(fd, 'w') as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


class UnixHTTP(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(15)
        self.sock.connect(KVMD)
