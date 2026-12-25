#!/usr/bin/env python3
"""Service de l'interface Portable : réglages du Pi, Wi-Fi, images ISO et écran.

Écoute sur un socket Unix réservé à nginx, derrière la connexion PiKVM.
"""
import contextlib
import functools
import grp
import hashlib
import json
import os
import re
import secrets
import shutil
import socket
import socketserver
import subprocess
import sys
import threading
import time
import types
import zoneinfo
from pathlib import Path
from urllib.parse import parse_qsl, quote

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
# commun d'abord : il évite de charger ssl.
from commun import RUN, WRITE, Refus, UnixHTTP, need, run, writable, write  # noqa: E402
from http.server import BaseHTTPRequestHandler  # noqa: E402
from cle import Cle  # noqa: E402
from ecran import Ecran  # noqa: E402
from iso import Iso  # noqa: E402
from maj import Maj  # noqa: E402
from sauvegarde import Sauvegarde  # noqa: E402
from suivi import Suivi  # noqa: E402

IFACE = 'wlan0'
CTRL = Path('/run/wpa_supplicant')
CONF = Path(f'/etc/wpa_supplicant/wpa_supplicant-{IFACE}.conf')
UNIT = f'wpa_supplicant@{IFACE}.service'
STORE = Path('/etc/kvmd/portable.json')
VIDEO = Path('/etc/kvmd/override.d/0100-portable.yaml')
EXTRAS = Path('/usr/share/kvmd/extras')
REGDOM = Path('/etc/conf.d/wireless-regdom')
NETWORKD = Path('/run/systemd/network')
HOTSPOT_NET = '05-portable-hotspot.network'
LOCALTIME = Path('/etc/localtime')
HOSTNAME = Path('/etc/hostname')
CONFIRM = 300  # secondes pour confirmer un nouveau réseau
SERVICES = {'webterm': 'kvmd-webterm.service', 'vnc': 'kvmd-vnc.service', 'janus': 'kvmd-janus.service'}
YAML = getattr(yaml, 'CSafeLoader', yaml.SafeLoader)  # Cinq fois plus rapide quand il existe
BUILTIN = {'webterm': {'name': 'Terminal', 'settings': [
    {'key': 'fontSize', 'label': 'Taille du texte', 'type': 'number', 'min': 10, 'max': 28, 'default': 15, 'unit': 'px'},
    {'key': 'theme', 'label': 'Couleurs', 'type': 'select', 'default': 'portable', 'options': [
        ['portable', "Assorties à l'interface"], ['black', 'Noir'], ['green', 'Vert sur noir'], ['light', 'Clair']]},
    {'key': 'cursorStyle', 'label': 'Curseur', 'type': 'select', 'default': 'block', 'options': [
        ['block', 'Bloc'], ['bar', 'Barre'], ['underline', 'Souligné']]},
    {'key': 'cursorBlink', 'label': 'Curseur clignotant', 'type': 'switch', 'default': True},
    {'key': 'scrollback', 'label': 'Lignes gardées en mémoire', 'type': 'number', 'min': 200, 'max': 20000, 'default': 2000},
]}}


# ===== Réglages des modules =====

KEPT = [None, {}]  # Marque du fichier, contenu


def store():
    """Réglages enregistrés, relus seulement si le fichier a changé. À ne pas modifier."""
    try:
        info = STORE.stat()
        mark = info.st_ino, info.st_mtime_ns, info.st_size
        if KEPT[0] != mark:
            KEPT[:] = [mark, json.loads(STORE.read_text())]
        return KEPT[1]
    except (OSError, ValueError):
        return {}


def save_store(key, value):
    with WRITE:
        if store().get(key) != value:
            with writable():
                write(STORE, json.dumps({**store(), key: value}, indent=1, ensure_ascii=False), 0o600)


def module_values(module):
    """Valeurs d'un seul module, pour les lectures fréquentes."""
    fields_ = schemas().get(module, {}).get('settings', [])
    values = {f['key']: f.get('default') for f in fields_}
    values.update({k: v for k, v in store().get('modules', {}).get(module, {}).items() if k in values})
    return values


SCHEMAS = [None, {}]


def schemas():
    """Réglages déclarés par les modules, relus seulement si un manifeste change."""
    mark = [(str(p), p.stat().st_mtime_ns) for p in sorted(EXTRAS.glob('*/manifest.yaml'))]
    if SCHEMAS[0] != mark:
        SCHEMAS[:] = [mark, read_schemas()]
    return SCHEMAS[1]


def read_schemas():
    result = json.loads(json.dumps(BUILTIN))
    for path in sorted(EXTRAS.glob('*/manifest.yaml')):
        try:
            data = yaml.load(path.read_text(), Loader=YAML)
            fields = [f for f in data.get('settings') or [] if isinstance(f, dict) and f.get('key') and f.get('type')]
            if fields:
                module = re.sub(r'[^a-zA-Z0-9_]+', '_', path.parent.name)
                result[module] = {'name': str(data.get('name', module)), 'settings': fields}
        except (OSError, yaml.YAMLError, AttributeError):
            continue
    return result


def module_state(module, schema, saved):
    values = {f['key']: f.get('default') for f in schema['settings']}
    values.update({k: v for k, v in saved.get(module, {}).items() if k in values})
    return {**schema, 'values': values}


def modules():
    saved = store().get('modules', {})
    return {m: module_state(m, s, saved) for m, s in schemas().items()}


def check_value(field, value):
    kind = field['type']
    if kind == 'switch':
        need(isinstance(value, bool), 'Valeur invalide')
    elif kind == 'number':
        need(isinstance(value, int) and not isinstance(value, bool)
             and field.get('min', value) <= value <= field.get('max', value), f"{field.get('label', 'Valeur')} : hors limites")
    elif kind == 'select':
        need(value in [o[0] if isinstance(o, list) else o for o in field.get('options', [])], 'Choix inconnu')
    else:
        need(isinstance(value, str) and len(value) <= 200, 'Texte trop long')


def set_module(data):
    module, key, value = data.get('id'), data.get('key'), data.get('value')
    schema = schemas().get(module)
    need(schema, 'Module inconnu')
    field = next((f for f in schema['settings'] if f['key'] == key), None)
    need(field, 'Réglage inconnu')
    check_value(field, value)
    with WRITE:
        kept = store().get('modules', {})
        save_store('modules', {**kept, module: {**kept.get(module, {}), key: value}})
    return modules()[module]


# ===== Raccourcis du KVM =====

def macros():
    saved = store().get('kvm_macros')
    return saved if isinstance(saved, list) else []


def set_macros(data):
    rows = data.get('macros')
    need(isinstance(rows, list) and len(rows) <= 60, 'Trop de raccourcis')
    clean = []
    for row in rows:
        name = str(row.get('name', '')).strip() if isinstance(row, dict) else ''
        need(0 < len(name) <= 30, 'Donne un nom au raccourci (30 caractères maximum)')
        keys, text = row.get('keys'), row.get('text')
        if keys:
            need(isinstance(keys, list) and len(keys) <= 5 and all(isinstance(k, str) and re.fullmatch('[A-Za-z0-9]{1,24}', k) for k in keys), 'Touche inconnue')
            clean.append({'name': name, 'keys': keys})
        else:
            need(isinstance(text, str) and 0 < len(text) <= 2000, 'Texte vide ou trop long')
            clean.append({'name': name, 'text': text, 'enter': row.get('enter') is True})
    save_store('kvm_macros', clean)
    return macros()


# ===== Système =====

def services():
    """{nom: activé} pour les services présents, en une seule commande."""
    found = {}
    for block in run('systemctl', 'show', '-p', 'Id,LoadState,UnitFileState', *SERVICES.values()).stdout.split('\n\n'):
        unit = fields(block)
        name = next((k for k, v in SERVICES.items() if v == unit.get('Id')), None)
        if name and unit.get('LoadState') not in ('not-found', None):
            found[name] = unit.get('UnitFileState') == 'enabled'
    return found


def regdom():
    try:
        lines = REGDOM.read_text().splitlines()
    except OSError:
        return None
    found = [re.match(r'^(#?)\s*WIRELESS_REGDOM="(\w\w)"', line) for line in lines]
    return {'value': next((m[2] for m in found if m and not m[1]), ''),
            'options': sorted({m[2] for m in found if m and m[2] != '00'})}


def power_save():
    if not shutil.which('iw'):
        return None
    out = run('iw', 'dev', IFACE, 'get', 'power_save').stdout
    return True if 'on' in out.split() else False if 'off' in out.split() else None


def video():
    if not VIDEO.parent.is_dir():
        return None
    try:
        data = yaml.safe_load(VIDEO.read_text())['kvmd']['streamer']
        return {k: v['default'] for k, v in data.items()}
    except (OSError, yaml.YAMLError, KeyError, TypeError):
        return {}


@functools.lru_cache
def zones():
    return ['UTC', *(z for z in zoneinfo.available_timezones() if '/' in z and not z.startswith(('Etc/', 'posix/', 'right/')))]


@functools.lru_cache
def kvmd_version():
    return run('pacman', '-Q', 'kvmd').stdout.strip().removeprefix('kvmd ') if shutil.which('pacman') else ''


def system():
    try:
        zone = str(LOCALTIME.resolve()).split('/zoneinfo/')[1]
    except (IndexError, OSError):
        zone = 'UTC'
    return {'hostname': socket.gethostname(), 'timezone': zone,
            'timezones': sorted({zone, *zones()}), 'services': services(),
            'regdom': regdom(), 'power_save': power_save(), 'video': video(), 'kvmd': kvmd_version()}


def set_system(data):
    if 'hostname' in data:
        name = str(data['hostname']).strip()
        need(re.fullmatch(r'[a-zA-Z0-9]([a-zA-Z0-9-]{0,30}[a-zA-Z0-9])?', name), 'Nom invalide : lettres, chiffres et tirets seulement (32 au plus)')
        with writable():
            write(HOSTNAME, name + '\n')
        socket.sethostname(name)
    elif 'timezone' in data:
        zone = str(data['timezone'])
        need(zone in zoneinfo.available_timezones() and Path('/usr/share/zoneinfo', zone).is_file(), 'Fuseau horaire inconnu')
        with writable():
            tmp = LOCALTIME.with_name('.portable-localtime')
            tmp.unlink(missing_ok=True)
            tmp.symlink_to(f'/usr/share/zoneinfo/{zone}')
            os.replace(tmp, LOCALTIME)
    elif 'service' in data:
        unit = SERVICES.get(data['service'])
        need(unit and isinstance(data.get('enabled'), bool), 'Service inconnu')
        with writable():
            result = run('systemctl', 'enable' if data['enabled'] else 'disable', '--now', unit, timeout=60)
        need(result.returncode == 0, 'Le service a refusé le changement')
    elif 'regdom' in data:
        info = regdom()
        need(info and data['regdom'] in info['options'], 'Pays inconnu')
        text = re.sub(r'(?m)^(WIRELESS_REGDOM=)', r'#\1', REGDOM.read_text())
        text = re.sub(rf'(?m)^#\s*(WIRELESS_REGDOM="{data["regdom"]}")', r'\1', text, count=1)
        with writable():
            write(REGDOM, text)
    elif 'power_save' in data:
        need(isinstance(data['power_save'], bool) and power_save() is not None, 'Réglage indisponible')
        set_power_save(data['power_save'])
        save_store('power_save', data['power_save'])
    else:
        raise Refus('Réglage inconnu')
    return system()


def set_power_save(value):
    need(run('iw', 'dev', IFACE, 'set', 'power_save', 'on' if value else 'off').returncode == 0, 'La carte Wi-Fi a refusé le réglage')


def set_video(data):
    limits = {'desired_fps': (1, 120), 'h264_bitrate': (25, 20000), 'h264_gop': (0, 60)}
    need(video() is not None, 'Réglage indisponible sur cette version de PiKVM')
    values = {k: data[k] for k in limits if k in data}
    need(values and all(type(v) is int and limits[k][0] <= v <= limits[k][1] for k, v in values.items()), 'Valeur vidéo hors limites')
    text = '# Écrit par l\'interface Portable (Réglages > KVM)\n' + yaml.safe_dump(
        {'kvmd': {'streamer': {k: {'default': v} for k, v in values.items()}}})
    with writable():
        previous = VIDEO.read_text() if VIDEO.exists() else None
        write(VIDEO, text)
        # Une configuration refusée empêcherait KVMD de démarrer : on la valide.
        try:
            valid = run('kvmd', '--dump-config', timeout=90).returncode == 0
        except (OSError, subprocess.SubprocessError):
            valid = False
        if not valid:
            if previous is None:
                VIDEO.unlink()
            else:
                write(VIDEO, previous)
    need(valid, 'PiKVM a refusé ces valeurs, rien n\'a été changé')
    return video()


def set_password(data):
    user, old, new = (str(data.get(k, '')) for k in ('user', 'old', 'new'))
    need(re.fullmatch(r'[a-z_][a-z0-9_-]{0,31}', user), "Nom d'utilisateur invalide")
    need(re.fullmatch(r'[\x21-\x7e]([\x20-\x7e]{6,126})[\x21-\x7e]', new), 'Nouveau mot de passe : 8 caractères au moins, sans accent')
    need(re.fullmatch(r'[\x20-\x7e]+', old), 'Mot de passe actuel refusé')
    conn = UnixHTTP('localhost')
    try:
        conn.request('GET', '/auth/check', headers={'X-KVMD-User': user, 'X-KVMD-Passwd': old})
        status = conn.getresponse().status
    finally:
        conn.close()
    if status != 200:
        time.sleep(2)
        raise Refus('Mot de passe actuel refusé. Si la double authentification est active, ajoute le code à la fin.')
    with writable():
        result = run('kvmd-htpasswd', 'set', '-i', user, data=new + '\n', timeout=60)
    need(result.returncode == 0, "PiKVM a refusé ce mot de passe, l'ancien reste valable")
    return {}


def action(data):
    command = {'restart-kvmd': ('restart', 'kvmd.service'), 'reboot': ('reboot',)}.get(data.get('name'))
    need(command, 'Action inconnue')
    threading.Timer(1, lambda: run('systemctl', *command, timeout=120)).start()
    return {}


# ===== Wi-Fi =====

def unescape(text):
    """Décode les SSID tels que wpa_supplicant les affiche."""
    table = {'n': b'\n', 'r': b'\r', 't': b'\t', 'e': b'\x1b', '"': b'"', '\\': b'\\'}
    out = b''
    for part in re.finditer(r'\\x([0-9a-fA-F]{2})|\\(.)|([^\\]+)', text):
        out += bytes.fromhex(part[1]) if part[1] else table.get(part[2], b'') if part[2] else part[3].encode()
    return out.decode('utf-8', 'replace')


def fields(text):
    return dict(line.split('=', 1) for line in text.splitlines() if '=' in line)


class Wifi:
    HOTSPOT_IP = '192.168.50.1'

    def __init__(self):
        self.hotspot = None  # {'id', 'ssid', 'password'} quand le Pi fait point d'accès
        self.nearby = []
        self.lock = threading.RLock()
        self.counter = 0
        self.problem = 'Préparation du Wi-Fi…'
        self.job = {'state': 'idle'}
        self.confirmed = threading.Event()

    # --- Dialogue avec wpa_supplicant ---

    @contextlib.contextmanager
    def channel(self, timeout=10):
        with self.lock:
            self.counter += 1
            path = RUN / f'wpa-{self.counter}'
        path.unlink(missing_ok=True)
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
            try:
                sock.bind(str(path))
                sock.settimeout(timeout)
                sock.connect(str(CTRL / IFACE))
                yield sock
            except (OSError, TimeoutError) as error:
                raise Refus('Le service Wi-Fi du Pi ne répond pas') from error
            finally:
                path.unlink(missing_ok=True)

    def ask(self, command):
        with self.channel() as sock:
            sock.send(command.encode())
            return sock.recv(65536).decode('utf-8', 'replace').rstrip('\n')

    def do(self, command, message='Le service Wi-Fi a refusé la commande'):
        need(self.ask(command) == 'OK', message)

    # --- Préparation ---

    def prepare(self):
        """Ouvre le canal de commande, absent d'une image PiKVM neuve."""
        try:
            if not CONF.exists():
                self.problem = "Le Wi-Fi n'est pas configuré par PiKVM sur cet appareil"
                return
            text = CONF.read_text()
            missing = [line for key, line in (('ctrl_interface', f'ctrl_interface={CTRL}'), ('update_config', 'update_config=1'))
                       if not re.search(rf'(?m)^\s*{key}\s*=', text)]
            if missing:
                self.enable(text, '\n'.join(missing) + '\n' + text)
            for _ in range(60):
                if self.alive():
                    break
                time.sleep(1)
            need(self.alive(), 'Le service Wi-Fi du Pi ne répond pas')
            self.recover()
            self.problem = ''
        except (Refus, OSError, subprocess.SubprocessError) as error:
            self.problem = str(error)
            print('Wi-Fi:', error, flush=True)

    def alive(self):
        try:
            return self.ask('PING') == 'PONG'
        except Refus:
            return False

    def enable(self, old, new):
        backup = CONF.with_name(CONF.name + '.portable-orig')
        with writable():
            if not backup.exists():
                write(backup, old, 0o600)
            write(CONF, new, 0o600)
        pid = int(run('systemctl', 'show', '-P', 'MainPID', UNIT).stdout.strip() or 0)
        if pid:
            os.kill(pid, 1)  # Relit la configuration sans arrêter le service
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                time.sleep(1)
                if self.alive() and self.status().get('wpa_state') == 'COMPLETED':
                    return
        with writable():
            write(CONF, old, 0o600)
        run('systemctl', 'restart', UNIT, timeout=60)
        raise Refus("Le Wi-Fi n'a pas accepté la gestion à distance. L'ancienne configuration a été remise.")

    def recover(self):
        """Service relancé pendant un essai : retour au réseau précédent."""
        for line in self.ask('LIST_NETWORKS').splitlines()[1:]:  # Point d'accès resté actif
            number, name = line.split('\t')[:2]
            if self.ask(f'GET_NETWORK {number} mode') == '2':
                values = modules()['wifi']['values']
                key = values['ap_password'] if len(values.get('ap_password') or '') >= 8 else store().get('hotspot_key', '')
                self.hotspot = {'id': int(number), 'ssid': unescape(name), 'password': key}
        pending = RUN / 'pending.json'
        if pending.exists():
            data = json.loads(pending.read_text())
            self.rollback(data['previous'], data['new'] if data['added'] else None)

    # --- Lecture ---

    def status(self):
        return fields(self.ask('STATUS'))

    def now(self):
        """Nom du réseau actuel et quelques détails, pour l'écran."""
        status = self.status()
        if status.get('wpa_state') != 'COMPLETED':
            return '', []
        signal = fields(self.ask('SIGNAL_POLL'))
        band = '5 GHz' if signal.get('FREQUENCY', '2').startswith('5') else '2,4 GHz'
        return unescape(status.get('ssid', '')), [f"Signal {signal.get('RSSI', '?')} dBm", f"{signal.get('LINKSPEED', '?')} Mb/s {band}"]

    def networks(self):
        rows = []
        for line in self.ask('LIST_NETWORKS').splitlines()[1:]:
            parts = line.split('\t')
            if len(parts) >= 4 and not (self.hotspot and parts[0] == str(self.hotspot['id'])):
                priority = self.ask(f'GET_NETWORK {parts[0]} priority')
                rows.append({'id': int(parts[0]), 'ssid': unescape(parts[1]), 'current': '[CURRENT]' in parts[3],
                             'open': self.ask(f'GET_NETWORK {parts[0]} key_mgmt') == 'NONE',
                             'hidden': self.ask(f'GET_NETWORK {parts[0]} scan_ssid') == '1',
                             'priority': int(priority) if re.fullmatch(r'-?\d+', priority) else 0})
        return sorted(rows, key=lambda n: -n['priority'])

    def state(self):
        if self.problem:
            return {'problem': self.problem}
        status = self.status()
        signal = fields(self.ask('SIGNAL_POLL'))
        online = status.get('wpa_state') == 'COMPLETED'
        number = lambda key: int(signal[key]) if re.fullmatch(r'-?\d+', signal.get(key, '')) else None
        job = dict(self.job)
        if time.monotonic() - job.pop('ended', time.monotonic()) > (60 if job['state'] == 'done' else 600):
            job = {'state': 'idle'}
        if 'until' in job:
            job['remaining'] = max(0, int(job.pop('until') - time.monotonic()))
        return {'problem': '', 'job': job, 'networks': self.networks(), 'hotspot': self.hotspot and {**self.hotspot, 'ip': self.HOTSPOT_IP}, 'status': {
            'online': online, 'ssid': unescape(status.get('ssid', '')) if online else '', 'ip': status.get('ip_address', ''),
            'gateway': self.gateway(), 'signal': number('RSSI'), 'speed': number('LINKSPEED'), 'frequency': number('FREQUENCY')}}

    def gateway(self):
        words = run('ip', '-4', 'route', 'show', 'default', 'dev', IFACE).stdout.split()
        return words[words.index('via') + 1] if 'via' in words else ''

    def scan(self):
        self.free()
        try:
            self.nearby = self.search()
        except Refus:
            if not (self.hotspot and self.nearby):
                raise  # En point d'accès, la carte ne sait pas toujours chercher
        return self.nearby

    def search(self):
        with self.channel(15) as sock:
            sock.send(b'ATTACH')
            sock.recv(4096)
            # TYPE=ONLY : la recherche ne provoque jamais de changement de réseau.
            sock.send(b'SCAN TYPE=ONLY')
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                event = sock.recv(4096).decode('utf-8', 'replace')
                need(event.strip() != 'FAIL', 'La recherche a échoué')
                if 'CTRL-EVENT-SCAN-RESULTS' in event or 'CTRL-EVENT-SCAN-FAILED' in event:
                    break
            sock.send(b'DETACH')
        best = {}
        for line in self.ask('SCAN_RESULTS').splitlines()[1:]:
            parts = line.split('\t')
            ssid = unescape(parts[4]) if len(parts) > 4 else ''
            if not ssid.strip('\0'):
                continue
            flags = parts[3]
            security = ('wpa23' if 'PSK' in flags and 'SAE' in flags else 'wpa3' if 'SAE' in flags else 'wpa2' if 'PSK' in flags
                        else 'unsupported' if re.search('EAP|WEP|OWE', flags) else 'open')
            if ssid not in best or int(parts[2]) > best[ssid]['signal']:
                best[ssid] = {'ssid': ssid, 'signal': int(parts[2]), 'frequency': int(parts[1]), 'security': security}
        return sorted(best.values(), key=lambda n: -n['signal'])

    # --- Modifications ---

    def free(self):
        need(not self.problem, self.problem)
        need(self.job['state'] not in ('connecting', 'confirm'), 'Un changement de réseau est déjà en cours')

    def save(self):
        if not self.hotspot:
            self.do('ENABLE_NETWORK all')
        with writable():
            answer = self.ask('SAVE_CONFIG')
            if self.hotspot:  # Le point d'accès ne doit jamais revenir tout seul au démarrage
                write(CONF, re.sub(r'\nnetwork=\{[^}]*?\n\s*mode=2\n.*?\n\}\n', '\n', CONF.read_text().replace('\n\tdisabled=1', ''), flags=re.S), 0o600)
            with contextlib.suppress(OSError):
                os.chmod(CONF, 0o600)
        need(answer == 'OK', "La configuration Wi-Fi n'a pas pu être enregistrée")

    def add(self, data):
        ssid, password = str(data.get('ssid', '')), str(data.get('password', ''))
        security = data.get('security', 'wpa2')
        need(1 <= len(ssid.encode()) <= 32 and ssid.isprintable(), 'Nom de réseau invalide')
        need(security in ('open', 'wpa2', 'wpa23', 'wpa3'), "Ce type de sécurité n'est pas pris en charge")
        if security != 'open':
            need(re.fullmatch(r'[\x20-\x7e]{8,63}', password), 'Le mot de passe Wi-Fi doit faire 8 à 63 caractères, sans accent')
        options = [('ssid', ssid.encode().hex()), ('priority', '0')]
        if data.get('hidden'):
            options.append(('scan_ssid', '1'))
        if security == 'open':
            options.append(('key_mgmt', 'NONE'))
        elif security == 'wpa3':
            options += [('key_mgmt', 'SAE'), ('ieee80211w', '2'), ('psk', f'"{password}"')]
        else:
            options.append(('psk', hashlib.pbkdf2_hmac('sha1', password.encode(), ssid.encode(), 4096, 32).hex()))
            options += [('key_mgmt', 'WPA-PSK WPA-PSK-SHA256'), ('ieee80211w', '1')] if security == 'wpa23' else [('key_mgmt', 'WPA-PSK')]
        new = self.ask('ADD_NETWORK')
        need(new.isdigit(), "Impossible d'ajouter le réseau")
        try:
            if security == 'wpa3':
                self.do('SET sae_pwe 2')
            for key, value in options:
                self.do(f'SET_NETWORK {new} {key} {value}', f'Réglage {key} refusé par la carte Wi-Fi')
        except Refus:
            self.ask(f'REMOVE_NETWORK {new}')
            raise
        return int(new)

    # --- Mots de passe gardés pour le QR ---

    def password(self, ssid):
        """'' si le réseau est ouvert, None si le mot de passe est inconnu."""
        kept = store().get('wifi_keys', {})
        if ssid in kept:
            return kept[ssid]
        if any(n['ssid'] == ssid and n['open'] for n in self.networks()):
            return ''
        for path in (CONF, CONF.with_name(CONF.name + '.portable-orig')):
            with contextlib.suppress(OSError):  # wpa_passphrase laisse le mot de passe en commentaire
                for block in re.findall(r'network=\{(.*?)\n\}', path.read_text(), re.S):
                    name, key = re.search(r'(?m)^\s*ssid="(.*)"$', block), re.search(r'(?m)^\s*#?psk="(.*)"$', block)
                    if name and key and name[1] == ssid:
                        return key[1]
        return None

    def keep(self, ssid, password):
        need(re.fullmatch(r'[\x20-\x7e]{8,63}', password), 'Mot de passe : 8 à 63 caractères')
        if modules()['wifi']['values'].get('keep', True):
            save_store('wifi_keys', {**store().get('wifi_keys', {}), ssid: password})

    # --- Point d'accès ---

    def hotspot_files(self, on):
        if on:
            NETWORKD.mkdir(parents=True, exist_ok=True)
            os.chmod(NETWORKD.parent, 0o755)
            write(NETWORKD / HOTSPOT_NET, f"""[Match]
Name={IFACE}

[Network]
Address={self.HOTSPOT_IP}/24
DHCPServer=yes
LinkLocalAddressing=no
IPv6AcceptRA=no

[DHCPServer]
PoolOffset=10
PoolSize=50
EmitDNS=no
EmitRouter=no
""")
        else:
            (NETWORKD / HOTSPOT_NET).unlink(missing_ok=True)
        run('networkctl', 'reload')
        run('networkctl', 'reconfigure', IFACE)

    def hotspot_on(self, _data=None):
        with self.lock:
            self.free()
            need(not self.hotspot, "Le point d'accès est déjà actif")
            with contextlib.suppress(Refus):
                self.scan()  # Tant que la carte sait encore chercher
            values = modules()['wifi']['values']
            ssid = (values.get('ap_name') or 'PiKVM').encode()[:32].decode(errors='ignore')
            password = store().get('hotspot_key') or ''
            if re.fullmatch(r'[\x20-\x7e]{8,63}', values.get('ap_password') or ''):
                password = values['ap_password']
            elif not password:
                password = ''.join(secrets.choice('abcdefghjkmnpqrstuvwxyz23456789') for _ in range(8))
                save_store('hotspot_key', password)
            new = self.ask('ADD_NETWORK')
            need(new.isdigit(), "Impossible de créer le point d'accès")
            try:
                psk = hashlib.pbkdf2_hmac('sha1', password.encode(), ssid.encode(), 4096, 32).hex()
                for key, value in (('ssid', ssid.encode().hex()), ('mode', '2'), ('frequency', '2437'), ('key_mgmt', 'WPA-PSK'),
                                   ('proto', 'RSN'), ('pairwise', 'CCMP'), ('group', 'CCMP'), ('psk', psk)):
                    self.do(f'SET_NETWORK {new} {key} {value}', "La carte Wi-Fi ne sait pas faire point d'accès")
                self.hotspot = {'id': int(new), 'ssid': ssid, 'password': password}
                self.hotspot_files(True)
                self.do(f'SELECT_NETWORK {new}')
                self.wait_link(new, 20)
                for _ in range(20):
                    if self.HOTSPOT_IP in run('ip', '-4', 'addr', 'show', 'dev', IFACE).stdout:
                        return self.state()
                    time.sleep(0.5)
                raise Refus("Le point d'accès n'a pas démarré")
            except BaseException:
                self.hotspot_off()
                raise

    def hotspot_off(self, _data=None):
        with self.lock:
            need(self.hotspot, "Le point d'accès est déjà arrêté")
            old, self.hotspot = self.hotspot, None
            self.hotspot_files(False)
            self.rollback(None, old['id'])
        return self.state()

    def replace_same(self, new):
        """Un réseau enregistré deux fois : le nouveau hérite de la priorité."""
        rows = self.networks()
        ssid = next(n['ssid'] for n in rows if n['id'] == new)
        for old in rows:
            if old['ssid'] == ssid and old['id'] != new:
                self.ask(f'SET_NETWORK {new} priority {old["priority"]}')
                self.do(f'REMOVE_NETWORK {old["id"]}')

    def remember(self, data):
        with self.lock:
            self.free()
            need(not any(n['current'] and n['ssid'] == data.get('ssid') for n in self.networks()),
                 'Ce réseau est utilisé en ce moment, son mot de passe fonctionne déjà')
            new = self.add(data)
            self.replace_same(new)
            self.save()
            if data.get('security') != 'open':
                self.keep(data['ssid'], data['password'])
        return self.state()

    def find(self, data):
        row = next((n for n in self.networks() if n['id'] == data.get('id') and n['ssid'] == data.get('ssid')), None)
        need(row, 'Réseau introuvable, recharge la page')
        return row

    def forget(self, data):
        with self.lock:
            self.free()
            row = self.find(data)
            need(not row['current'], "Le Pi utilise ce réseau. Connecte-le d'abord à un autre.")
            self.do(f'REMOVE_NETWORK {row["id"]}')
            self.save()
            kept = store().get('wifi_keys', {})
            if row['ssid'] in kept:
                save_store('wifi_keys', {k: v for k, v in kept.items() if k != row['ssid']})
        return self.state()

    def order(self, data):
        with self.lock:
            self.free()
            ids = data.get('ids')
            need(isinstance(ids, list) and sorted(ids) == sorted(n['id'] for n in self.networks()), 'La liste a changé, recharge la page')
            for rank, network in enumerate(reversed(ids)):
                self.do(f'SET_NETWORK {network} priority {rank}')
            self.save()
        return self.state()

    def connect(self, data):
        with self.lock:
            self.free()
            added = 'id' not in data
            row = None if added else self.find(data)
            current = next((n for n in self.networks() if n['current']), None)
            if self.hotspot:
                current = {'id': self.hotspot['id'], 'ssid': self.hotspot['ssid']}
            need(not (current and self.status().get('wpa_state') == 'COMPLETED' and current['ssid'] == data.get('ssid')),
                 'Le Pi est déjà connecté à ce réseau')
            new = self.add(data) if added else row['id']
            previous = current['id'] if current else None
            self.confirmed.clear()
            write(RUN / 'pending.json', json.dumps({'previous': previous, 'new': new, 'added': added}), 0o600)
            self.job = {'state': 'connecting', 'ssid': data['ssid'], 'previous': current['ssid'] if current else ''}
            threading.Thread(target=self.switch, args=(previous, new, added, data), daemon=True).start()
        return self.state()

    def switch(self, previous, new, added, data):
        ssid = self.job['ssid']
        back = self.job['previous']
        local = data.get('local') or self.hotspot  # Devant l'écran, ou depuis le point d'accès
        try:
            time.sleep(0.1 if data.get('local') else 1.5)  # Laisse partir la réponse
            if self.hotspot:
                self.hotspot_files(False)
            self.do(f'SELECT_NETWORK {new}')
            self.wait_link(new)
            address = self.wait_address()
            if previous is not None and not local:
                self.job = {'state': 'confirm', 'ssid': ssid, 'previous': back, 'ip': address, 'until': time.monotonic() + CONFIRM}
                need(self.confirmed.wait(CONFIRM), f"Personne n'a pu joindre le Pi sur « {ssid} »")
            if self.hotspot:
                self.ask(f"REMOVE_NETWORK {self.hotspot['id']}")
                self.hotspot = None
            if added:
                self.replace_same(new)
            self.save()
            if data.get('password') and data.get('security') != 'open':
                with contextlib.suppress(Refus):
                    self.keep(ssid, data['password'])
            self.job = {'state': 'done', 'ssid': ssid, 'message': f'Connecté à « {ssid} »', 'ended': time.monotonic()}
        except Exception as error:  # pylint: disable=broad-except
            print('Wi-Fi:', type(error).__name__, error, flush=True)
            reason = str(error) if isinstance(error, Refus) else 'Erreur inattendue'
            if self.hotspot:
                self.hotspot_files(True)
            self.rollback(previous, new if added else None)
            self.job = {'state': 'error', 'ssid': ssid, 'message': reason + (f'. Retour à « {back} ».' if back else '.'), 'ended': time.monotonic()}
        finally:
            (RUN / 'pending.json').unlink(missing_ok=True)

    def wait_link(self, network, seconds=30):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            time.sleep(1)
            status = self.status()
            if status.get('wpa_state') == 'COMPLETED' and status.get('id') == str(network):
                return
            row = next((r for r in self.ask('LIST_NETWORKS').splitlines() if r.startswith(f'{network}\t')), '')
            need('TEMP-DISABLED' not in row, 'Connexion refusée : le mot de passe est sans doute faux')
        raise Refus('Réseau introuvable ou trop faible')

    def wait_address(self, seconds=35):
        """Attend une adresse ET une passerelle qui répond sur ce réseau."""
        if shutil.which('networkctl'):
            run('networkctl', 'reconfigure', IFACE)
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            time.sleep(1.5)
            address, gateway = self.status().get('ip_address'), self.gateway()
            if address and gateway and not address.startswith('169.254.'):
                run('ping', '-c1', '-W1', '-I', IFACE, gateway)
                near = run('ip', 'neigh', 'show', gateway, 'dev', IFACE).stdout
                if 'lladdr' in near and 'FAILED' not in near:
                    return address
        raise Refus("Ce réseau n'a pas donné d'adresse au Pi")

    def rollback(self, previous, added):
        for attempt in range(3):
            try:
                if previous is not None:
                    self.do(f'SELECT_NETWORK {previous}')
                    with contextlib.suppress(Refus):
                        self.wait_link(previous, 25)
                if added is not None:
                    self.ask(f'REMOVE_NETWORK {added}')
                if not self.hotspot:
                    self.do('ENABLE_NETWORK all')
                if self.status().get('wpa_state') != 'COMPLETED':
                    self.ask('REASSOCIATE')
                if shutil.which('networkctl'):
                    run('networkctl', 'reconfigure', IFACE)
                (RUN / 'pending.json').unlink(missing_ok=True)
                return
            except (Refus, OSError, subprocess.SubprocessError) as error:
                print('Wi-Fi, retour arrière', attempt + 1, error, flush=True)
                time.sleep(3)
        # Dernier recours : relire la configuration de la carte, jamais modifiée.
        run('systemctl', 'restart', UNIT, timeout=60)

    def confirm(self, _data):
        need(self.job['state'] == 'confirm', 'Aucun changement à confirmer')
        self.confirmed.set()
        return {}

    def pending(self):
        return {'confirm': self.job['state'] == 'confirm'}


WIFI = Wifi()
ISO = Iso(lambda: module_values('iso'), lambda names: save_store('iso_recent', names), store().get('iso_recent') or [])
CLE = ISO.cle = Cle(lambda: module_values('cle'), ISO)
STORAGE = {'/iso': ISO, '/cle': CLE}
ECRAN = Ecran(WIFI, ISO, store, save_store)


def ready_to_update():
    need(ISO.mode()[0] != 'disk', "Tout le stockage est prêté au PC. Termine d'abord ce mode dans ISO.")
    need(all(f.job['state'] != 'run' and not f.uploading() for f in STORAGE.values()) and not ISO.kvmd_uploading(),
         'Un envoi ou une opération sur le stockage est en cours')
    need(ECRAN.update_job['state'] != 'run', "L'écran se met à jour en ce moment")
    battery = ECRAN.battery
    need(not battery or battery['percent'] >= 10 or (ECRAN.rate() or 0) > 0, 'Batterie trop faible. Branche le chargeur.')


ECRAN.set_module = set_module
SUIVI = ECRAN.suivi = Suivi(ECRAN, lambda: module_values('batterie'), power_save, set_power_save)
MAJ = ECRAN.maj = Maj(ready_to_update, ECRAN)
BACKUP = Sauvegarde(types.SimpleNamespace(
    store=store, save_store=save_store, schemas=schemas, modules=modules, check_value=check_value, system=system, set_system=set_system,
    set_video=set_video, set_macros=set_macros, wifi=WIFI, wifi_file=CONF, ecran=ECRAN, battery=SUIVI, maj=MAJ))
GET = {'/kvm/macros': macros, '/state': lambda: {'system': system(), 'modules': modules()}, '/modules': modules,
       '/wifi': WIFI.state, '/wifi/pending': WIFI.pending, '/iso': ISO.state, '/cle': CLE.state, '/ecran': ECRAN.state, '/ecran/image': ECRAN.screen, '/maj': MAJ.state,
       '/batterie': SUIVI.state, '/batterie/bref': SUIVI.brief}
POST = {'/kvm/macros': set_macros, '/module': set_module, '/system': set_system, '/video': set_video, '/password': set_password, '/action': action,
        '/wifi/scan': lambda _: WIFI.scan(), '/wifi/save': WIFI.remember, '/wifi/connect': WIFI.connect,
        '/wifi/confirm': WIFI.confirm, '/wifi/forget': WIFI.forget, '/wifi/order': WIFI.order, **{prefix + path: work for prefix, files in STORAGE.items() for path, work in files.routes().items()},
        '/wifi/hotspot': lambda d: WIFI.hotspot_on() if d.get('on') else WIFI.hotspot_off(),
        '/ecran/set': ECRAN.set, '/ecran/pages': ECRAN.set_pages, '/ecran/update': ECRAN.update, '/ecran/move': ECRAN.inject,
        '/ecran/live': ECRAN.live, '/ecran/watch': ECRAN.watch, '/ecran/script': ECRAN.set_script,
        '/maj/check': MAJ.check, '/maj/start': MAJ.start,
        '/batterie/eco': SUIVI.choose, '/batterie/clear': SUIVI.clear,
        '/sauvegarde/export': BACKUP.export, '/sauvegarde/read': BACKUP.read, '/sauvegarde/restore': BACKUP.restore}


class Handler(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.0'
    timeout = 30

    def address_string(self):
        return 'nginx'

    def log_message(self, *_args):
        pass

    def answer(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        with contextlib.suppress(OSError):  # Le navigateur est peut-être déjà parti
            self.end_headers()
            self.wfile.write(body)

    def handle_call(self, call):
        try:
            self.answer(200, {'ok': True, 'result': call()})
        except Refus as error:
            self.answer(409, {'ok': False, 'error': str(error)})
        except Exception as error:  # pylint: disable=broad-except
            print(self.path, type(error).__name__, error, flush=True)
            self.answer(500, {'ok': False, 'error': 'Erreur interne du service Portable'})

    def do_GET(self):  # pylint: disable=invalid-name
        path, _, query = self.path.partition('?')
        call = GET.get(path)
        prefix, _, name = path.rpartition('/')
        if name == 'file' and prefix in STORAGE:
            self.send_file(prefix, dict(parse_qsl(query)))
        elif call:
            self.handle_call(call)
        else:
            self.answer(404, {'ok': False, 'error': 'Inconnu'})

    def send_file(self, prefix, query):
        """nginx envoie lui-même le fichier, reprise comprise."""
        try:
            path, name = STORAGE[prefix].download(query.get('path', ''))
        except Refus as error:
            self.answer(409, {'ok': False, 'error': str(error)})
            return
        self.send_response(200)
        self.send_header('Content-Type', 'application/octet-stream')
        self.send_header('Content-Disposition', f"attachment; filename*=UTF-8''{quote(name, safe='')}")
        self.send_header('X-Accel-Redirect', f'/portable/files{prefix}/' + quote(path))
        self.send_header('Content-Length', '0')
        self.end_headers()

    def do_POST(self):  # pylint: disable=invalid-name
        path, _, query = self.path.partition('?')
        prefix, _, name = path.rpartition('/')
        if name == 'chunk' and prefix in STORAGE and self.headers.get('X-Portable') == '1':
            self.handle_call(lambda: STORAGE[prefix].chunk(dict(parse_qsl(query)), self.rfile, int(self.headers.get('Content-Length', 0))))
            return
        call = POST.get(self.path)
        size = self.headers.get('Content-Length', '')
        # L'en-tête X-Portable empêche un autre site d'envoyer une commande.
        if not call or self.headers.get('X-Portable') != '1' or not size.isdigit() or int(size) > (1 << 20 if path.startswith('/sauvegarde/') else 262144):
            self.answer(400, {'ok': False, 'error': 'Demande invalide'})
            return
        try:
            data = json.loads(self.rfile.read(int(size)))
            assert isinstance(data, dict)
        except (ValueError, AssertionError):
            self.answer(400, {'ok': False, 'error': 'Demande invalide'})
            return
        self.handle_call(lambda: call(data))


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def main():
    RUN.mkdir(mode=0o755, exist_ok=True)
    path = RUN / 'api.sock'
    path.unlink(missing_ok=True)
    os.umask(0o077)
    server = Server(str(path), Handler)
    os.chown(path, 0, grp.getgrnam('kvmd-nginx').gr_gid)
    os.chmod(path, 0o660)
    saved = store().get('power_save')
    if isinstance(saved, bool) and power_save() is not None:
        with contextlib.suppress(Refus):
            set_power_save(saved)
    threading.Thread(target=WIFI.prepare, daemon=True).start()
    threading.Thread(target=ISO.watch, daemon=True).start()
    threading.Thread(target=CLE.watch, daemon=True).start()
    ECRAN.load()
    ECRAN.menus_reset()
    ECRAN.start()
    MAJ.recover()
    threading.Thread(target=SUIVI.watch, daemon=True).start()
    server.serve_forever(poll_interval=None)  # Dort jusqu'à la prochaine demande


if __name__ == '__main__':
    main()
