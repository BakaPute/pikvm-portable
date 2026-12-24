#!/usr/bin/env python3
"""Service V3.4 inchangé, plus le nom, l'interface et la durée pour l'écran."""
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, '/root')
import PiKVM_V3_4 as v34  # noqa: E402

cache = {'at': 0.0, 'iface': '<no-iface>'}


def interface():
    if time.monotonic() - cache['at'] >= 3:
        cache['at'] = time.monotonic()
        try:
            words = subprocess.run(['ip', '-4', 'route', 'show', 'default'],
                                   capture_output=True, text=True, timeout=2).stdout.split()
            cache['iface'] = words[words.index('dev') + 1]
        except (OSError, ValueError, IndexError, subprocess.SubprocessError):
            cache['iface'] = '<no-iface>'
    return cache['iface']


def clean(value, size):
    return ''.join(c for c in value if 32 <= ord(c) < 127 and c not in ',*')[:size]


def values():
    minutes = int(float(Path('/proc/uptime').read_text().split()[0])) // 60
    uptime = f'{minutes // 1440}d {minutes // 60 % 24}h {minutes % 60}m'
    return clean(socket.gethostname(), 18), clean(interface(), 11), uptime


original = v34.ask


def ask(fd, op, reply, *args):
    answer = original(fd, op, reply, *args)
    if op == 'PING3X':
        try:
            os.write(fd, v34.frame(','.join(('ECRAN32', '00000000', *values()))))
        except OSError:
            pass
    return answer


v34.ask = ask

if __name__ == '__main__':
    sys.argv = [sys.argv[0], 'daemon']
    v34.main()
