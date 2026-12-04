"""Authenticated Portable OS adapter for the revision-C UART bridge."""
import json
import os
from pathlib import Path
import secrets
import tempfile
import threading
import time


PROFILE = Path('/etc/pikvm-rp2040/revision-c')
RUNTIME = Path('/run/pikvm-rp2040')
LIMITS = ((0, 3), (0, 100), (1, 255), (0, 1), (30, 75),
          (35, 80), (30, 100), (1, 10), (5, 50), (2, 49))
WRITE_LOCK = threading.Lock()


class HardwareError(Exception):
    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


def valid_settings(values):
    return (isinstance(values, list) and len(values) == len(LIMITS)
            and all(type(value) is int and low <= value <= high
                    for value, (low, high) in zip(values, LIMITS))
            and values[4] + 5 <= values[5] and values[9] < values[8])


def status():
    if not PROFILE.is_file():
        return {'profile': 'historical', 'connected': False}
    offline = {'profile': 'revision-c', 'connected': False}
    try:
        with (RUNTIME / 'status.json').open(encoding='ascii') as handle:
            data = json.loads(handle.read(2048))
        age = (int(time.monotonic() * 1000) - data['monotonic_ms']) & 0xffffffff
        if age > 2500 or not data['connected']:
            return offline
        return {**data, 'profile': 'revision-c'}
    except (OSError, KeyError, TypeError, ValueError):
        return offline


def battery_status():
    current = status()
    if not current.get('hardware_fresh') or not current.get('flags', 0) & 1:
        return None
    return {'percent': round(current['centipercent'] / 100, 1),
            'voltage': round(current['millivolts'] / 1000, 3),
            'charging': None, 'charge_rate': None, 'state': 'Alimentation inconnue'}


def request(data):
    if (not isinstance(data, dict) or set(data) != {'session', 'previous', 'values'}
            or type(data['session']) is not int or not valid_settings(data['previous'])
            or not valid_settings(data['values'])):
        raise HardwareError('Réglages matériels invalides.', 400)
    with WRITE_LOCK:
        current = status()
        if not current.get('hardware_fresh'):
            raise HardwareError('Liaison RP2040 indisponible.', 503)
        if current['session'] != data['session'] or current.get('settings') != data['previous']:
            raise HardwareError('Les réglages ont changé. Actualiser avant de réessayer.', 409)
        target = RUNTIME / 'command'
        if target.exists() and time.time() - target.stat().st_mtime < 5:
            with target.open(encoding='ascii') as handle:
                token = handle.read(32)
            if token != current.get('command') or current.get('command_result') == -1:
                raise HardwareError('Synchronisation matérielle en cours.', 409)
        token = secrets.token_hex(16)
        line = f"{token} {data['session']} " + ' '.join(map(str, data['previous'] + data['values'])) + '\n'
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='ascii', dir=RUNTIME,
                                             delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(line)
            os.replace(temporary, target)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    return {'command': token}
