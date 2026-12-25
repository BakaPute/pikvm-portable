"""Écran et molette : liaison avec le RP2040, pages et modules.

Le RP2040 dessine et navigue seul ; ce fichier lui fournit le contenu. Un module
ajoute ses pages avec /usr/share/kvmd/extras/<nom>/ecran.py, voir LISEZMOI.md.
"""
import base64
import collections
import contextlib
import fcntl
import hashlib
import importlib.util
import os
import queue
import re
import secrets
import select
import socket
import termios
import threading
import time
import tty
from pathlib import Path

from commun import Refus, need, run
from ecran_texte import encode
from suivi import duration
from voyant import EXAMPLE, MODES, Script, measure, rgb

PORT = '/dev/ttyAMA0'
EXTRAS = Path('/usr/share/kvmd/extras')
FIRMWARE = Path(__file__).resolve().parent / 'ecran-rp2040.py'
BOOT = Path('/boot/config.txt')
OVERLAY = 'dtoverlay=gpio-poweroff,gpiopin=17,active_delay_ms=100,inactive_delay_ms=100,timeout_ms=10000'
MOUNTS = Path('/proc/mounts')
STOP = Path('/run/pikvm-stop.lock')
GADGET = Path('/sys/kernel/config/usb_gadget')
SEP, ITEM = b'\x1f', b'\x1e'
CHUNK = 40  # Lignes par menu ; la suite passe dans un sous-menu
DEFAULTS = {'light': 80, 'dim': 60, 'off': 300, 'reverse': False, 'steps': 4, 'rotate': False, 'led': True,
            'home': 10, 'low': 4, 'order': [], 'hidden': [], 'speed': 2, 'led_mode': 'etat', 'led_color': '#00a0ff', 'led_light': 10,
            'led_effect': 0, 'led_sleep': False, 'led_alert': True, 'led_swap': False}
LIVE = ('light', 'led_light', 'led_color')  # Essayables sans rien enregistrer


# ===== Briques à la disposition des modules =====

class Ligne:
    def __init__(self, kind, text, value='', extra=b'', run=None, live=None, menu=None, key=None):
        self.kind, self.text, self.value, self.extra = kind, str(text), str(value), extra
        self.run, self.live, self.menu, self.key = run, live, menu, key


def lien(text, menu, value='', title=None, key=None):
    """Ouvre un sous-menu. menu : fonction qui renvoie la liste des lignes."""
    return Ligne('>', text, value, menu=(title or text, menu), key=key)


def action(text, run, confirm='', value='', key=None):
    """run() peut renvoyer un message à afficher."""
    return Ligne('!', text, value, encode(confirm), run=lambda _: run(), key=key)


def bascule(text, value, run, key=None):
    return Ligne('x', text, int(bool(value)), run=lambda v: run(v == '1'), key=key)


def choix(text, value, run, key=None):
    return Ligne('o', text, int(bool(value)), run=lambda _: run(), key=key)


def nombre(text, value, run, low, high, step=1, unit='', live=None, key=None):
    """live(valeur) : appelé pendant le réglage, avant validation."""
    return Ligne('#', text, int(value), encode(f'{low},{high},{step},{unit}'), run=lambda v: run(int(v)),
                 live=live and (lambda v: live(int(v))), key=key)


def saisie(text, run, title='', value='', key=None):
    return Ligne('T', text, value, encode(title or text), run=run, key=key)


def info(text, value='', key=None):
    return Ligne('-', text, value, key=key)


class Page:
    """Une carte de l'écran d'accueil et son menu.

    card() renvoie (genre, champ...) : 'i' texte avec icône (5 lignes), 'g' jauges
    (nom, pourcentage, texte, répété), 'a' accueil, 'b' batterie.
    icon : 16 lignes de 16 caractères, « # » = allumé.
    """
    def __init__(self, name, title, card, menu=None, icon='', every=10):
        self.id, self.title, self.card, self.menu, self.every = name, title, card, menu or (lambda: []), every
        rows = [r.ljust(16)[:16] for r in icon.strip('\n').split('\n')[:16]] if icon else []
        rows += [' ' * 16] * (16 - len(rows))
        self.icon = bytes(sum((rows[p * 8 + b][x] == '#') << b for b in range(8)) for p in range(2) for x in range(16)).hex() if icon else ''


# ===== Protocole =====

def seal(body):
    return b'%04X%04X' % (sum(body) & 65535, (sum(body[:len(body) // 2]) * 31 + len(body)) & 65535)


def frame(text):
    raw = text.encode()
    return raw + b'*%02X\n' % (sum(raw) & 255)


class Liaison:
    """Port série : messages confirmés, répétés tant que le RP2040 n'a pas répondu."""
    def __init__(self, on_hello, on_event, on_raw):
        self.on_hello, self.on_event, self.on_raw = on_hello, on_event, on_raw
        self.fd = None
        self.lock = threading.Lock()
        self.queue = collections.deque()
        self.replies = queue.Queue()
        self.pipe = os.pipe()
        self.seq = secrets.randbelow(100)
        self.current = None
        self.sent = 0.0
        self.tries = 0
        self.linked = False
        self.heard = 0.0
        self.event = None

    def open(self):
        fd = os.open(PORT, os.O_NOCTTY | os.O_RDWR | os.O_NONBLOCK)
        try:
            fcntl.ioctl(fd, termios.TIOCEXCL)
            tty.setraw(fd)
            mode = termios.tcgetattr(fd)
            mode[4] = mode[5] = termios.B115200
            mode[2] &= ~termios.CRTSCTS
            termios.tcsetattr(fd, termios.TCSAFLUSH, mode)
        except BaseException:
            os.close(fd)
            raise
        self.fd = fd

    def write(self, data):
        with self.lock:
            while data:
                try:
                    data = data[os.write(self.fd, data):]
                except BlockingIOError:
                    select.select([], [self.fd], [], 1)

    def send(self, kind, body=b''):
        if self.linked:
            self.queue.append((kind, body))
            os.write(self.pipe[1], b'.')

    def patience(self):
        return 0.25 + len(self.current) / 6000 * (1 + self.tries)

    def pump(self):
        now = time.monotonic()
        if self.current is None and self.queue:
            kind, body = self.queue.popleft()
            self.seq = (self.seq + 1) % 100
            message = b'%02d' % self.seq + kind.encode() + body
            self.current = b'\x01' + message + seal(message) + b'\n'
            self.tries = 0
            self.sent = 0.0
        if self.current and now - self.sent > self.patience():
            if self.tries >= 20:
                self.drop()
                return
            self.tries += 1
            self.sent = now
            self.write(self.current)

    def drop(self):
        self.linked = False
        self.current = None
        self.queue.clear()

    def loop(self):
        buf = b''
        while True:
            # Dort jusqu'au prochain octet, au prochain envoi ou à la prochaine répétition.
            rest = max(0.01, self.sent + self.patience() - time.monotonic()) if self.current else 1.0
            ready = select.select([self.fd, self.pipe[0]], [], [], rest)[0]
            data = b''
            try:
                if self.pipe[0] in ready:
                    os.read(self.pipe[0], 4096)
                if self.fd in ready:
                    data = os.read(self.fd, 4096)
                    if not data:  # Port disparu : sans ça, la boucle tournerait à vide
                        raise OSError('port série fermé')
            except BlockingIOError:
                pass
            buf += data
            while b'\n' in buf:
                line, buf = buf.split(b'\n', 1)
                try:
                    self.line(line)
                except (ValueError, TypeError, IndexError) as error:  # Un message inattendu ne doit jamais couper la liaison
                    print('Écran, message ignoré:', line[:40], error, flush=True)
            if len(buf) > 8192:
                buf = b''
            if self.linked and time.monotonic() - self.heard > 8:
                self.drop()
            self.pump()

    def line(self, line):
        if line[:1] == b'\x01':
            body = line[1:-8]
            if seal(body) != line[-8:]:
                return
            self.heard = time.monotonic()
            kind = body[:1]
            if kind == b'K':
                if self.current and self.current[1:3] == body[1:3]:
                    self.current = None
            elif kind == b'N':
                self.on_hello(*body[1:].split(SEP))
            elif kind == b'E':
                ack = b'k' + body[1:3]
                self.write(b'\x01' + ack + seal(ack) + b'\n')
                if self.linked and body != self.event:
                    self.event = body
                    self.on_event(body[3:4], body[4:].split(SEP))
            else:
                self.on_raw(kind, body[1:])
        else:
            text = line.split(b'*')[0].decode('ascii', 'ignore')
            if frame(text) == line + b'\n':
                self.replies.put(text.split(','))

    def ask(self, op, reply, *args, timeout=1.0, tries=3):
        """Commande texte, comprise aussi par la V3.4."""
        for _ in range(tries):
            seq = secrets.token_hex(4)
            while not self.replies.empty():
                self.replies.get_nowait()
            self.write(frame(','.join([op, seq, *map(str, args)])))
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                try:
                    parts = self.replies.get(timeout=max(0.01, end - time.monotonic()))
                except queue.Empty:
                    break
                if parts[:2] == [reply, seq]:
                    return parts[2:]
        return None


class Geste:
    """Appui long de la V3.4 (compte à rebours affiché par l'ancienne version)."""
    def __init__(self):
        self.start = self.up = None
        self.ready = self.long = False

    def step(self, now, down):
        if not self.ready:
            if down:
                self.up = None
            elif self.up is None:
                self.up = now
            elif now - self.up >= 1:
                self.ready = True
            return 'WAIT'
        if down:
            self.up = None
            self.start = self.start or now
            held = now - self.start
            if held >= 10:
                self.__init__()
                return 'NO'
            if held >= 3:
                self.long = True
                return 'GO'
            return str(int(held) + 1)
        if self.long:
            self.up = self.up or now
            if now - self.up >= 0.5:
                self.__init__()
                return 'STOP'
            return 'GO'
        self.start = None
        return 'READY'


def cpu(previous=[0, 0]):  # pylint: disable=dangerous-default-value
    values = list(map(int, Path('/proc/stat').read_text().splitlines()[0].split()[1:9]))
    total, idle = sum(values), sum(values[3:5])
    load = round(100 * (1 - (idle - previous[1]) / max(1, total - previous[0])))
    previous[:] = total, idle
    return max(0, min(100, load))


def memory():
    values = {k: int(v.split()[0]) // 1024 for k, v in (r.split(':') for r in Path('/proc/meminfo').read_text().splitlines()) if v.split()}
    return values['MemTotal'] - values['MemAvailable'], values['MemTotal']


def heat():
    try:
        return int(Path('/sys/class/thermal/thermal_zone0/temp').read_text()) / 1000
    except (OSError, ValueError):
        return None


def address():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(('192.0.2.1', 9))
            return sock.getsockname()[0]
    except OSError:
        return ''


# ===== Écran =====

class Ecran:
    def __init__(self, wifi, iso, store, save):
        self.wifi, self.iso, self.store, self.save_store = wifi, iso, store, save
        self.suivi = None  # Suivi de la batterie, relié par api.py
        self.eco = False   # Mode économie : l'écran s'éteint plus vite
        self.maj = None  # Mise à jour depuis GitHub, reliée par api.py
        self.link = Liaison(self.hello, self.on_event, self.on_raw)
        self.version = ''
        self.trial = False
        self.token = None
        self.synced = 0.0
        self.legacy = False
        self.pages = {}
        self.errors = {}
        self.menus = {}          # id -> (titre, fonction)
        self.rows = {}           # id -> {clé: Ligne}
        self.recent = collections.deque(maxlen=5)
        self.cards = {}
        self.due = {}
        self.focus = 'accueil'
        self.jobs = queue.Queue()
        self.started = None      # Début de l'action en cours
        self.busy_shown = False
        self.battery = None
        self.history = collections.deque(maxlen=90)
        self.low_since = None
        self.stopping = False
        self.update_job = {'state': 'idle'}
        self.paused = threading.Event()
        self.mirror_until = 0.0
        self.mirror = bytearray(1024)
        self.remote = queue.Queue()
        self.remote_run = None
        self.light_saved = None
        self.problem = ''
        self.preview = {}        # Valeurs en cours de réglage
        self.changed = threading.Condition()
        self.tick = threading.Event()  # Réveille refresh() sans attendre son heure
        self.asleep = False            # Écran éteint : inutile de préparer ses pages
        self.signal_read = 0.0
        self.rev = self.frames = 0
        self.level = [None, '']  # Signal Wi-Fi et prise USB, pour le voyant
        self.led_sent = None
        self.script = Script()

    # --- Réglages ---

    def bump(self):
        """Prévient les pages web ouvertes."""
        with self.changed:
            self.rev += 1
            self.changed.notify_all()

    def shown(self):
        return {**self.config(), **self.preview}

    def try_out(self, **values):
        """Applique tout de suite, sans enregistrer."""
        self.preview.update(values)
        if 'light' in values:
            self.send_config()
        self.bump()

    def config(self):
        return {**DEFAULTS, **self.store().get('ecran', {})}

    def configure(self, **values):
        self.save_store('ecran', {**self.store().get('ecran', {}), **values})
        for key in values:
            self.preview.pop(key, None)
        self.send_config()
        self.bump()

    def send_config(self):
        c = self.shown()
        if self.eco:
            c = {**c, 'dim': min(c['dim'] or 10, 10), 'off': min(c['off'] or 30, 30)}
        self.link.send('H', b'%d,%d,%d,%d,%d,%d,%d,%d,%d' % (
            c['light'], c['dim'], c['off'], c['reverse'], c['steps'], c['rotate'], c['led'], c['speed'], c['home']))

    # --- Pages ---

    def load(self):
        import ecran_pages  # pylint: disable=import-outside-toplevel
        found, self.errors = {}, {}
        for page in ecran_pages.pages(self):
            found[page.id] = page
        for path in sorted(EXTRAS.glob('*/ecran.py')):
            name = path.parent.name
            if name == 'portable':
                continue
            try:
                spec = importlib.util.spec_from_file_location(f'ecran_{name}', path)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                for page in module.pages(self):
                    found[page.id] = page
            except Exception as error:  # pylint: disable=broad-except
                self.errors[name] = f'{type(error).__name__}: {error}'
                print('Écran, module', name, self.errors[name], flush=True)
        self.pages = found

    def ordered(self):
        # L'accueil est toujours la première page : un clic ouvre les autres.
        order = ['accueil', *(p for p in self.config()['order'] if p != 'accueil')]
        known = [p for p in order if p in self.pages]
        return known + [p for p in self.pages if p not in known]

    def visible(self):
        shown = [p for p in self.ordered() if p == 'accueil' or p not in self.config()['hidden']]
        return shown if len(shown) > 1 else self.ordered()

    def arrange(self, order=None, hidden=None):
        values = {}
        if order is not None:
            values['order'] = [p for p in order if p in self.pages]
        if hidden is not None:
            values['hidden'] = [p for p in hidden if p in self.pages and p != 'accueil']
            need(len(values['hidden']) < len(self.pages) - 1, 'Garde au moins une page en plus de l\'accueil')
        self.configure(**values)
        self.link.send('C', SEP.join(encode(p) for p in self.visible()))
        self.due.clear()

    # --- Envois ---

    def hello(self, version, external, token):
        self.version = version.decode('ascii', 'replace')
        self.trial = external == b'1'
        self.legacy = False
        if self.link.linked and token == self.token and time.monotonic() - self.synced < 3:
            return
        # L'écran redit bonjour tant qu'il lui manque ses pages : on renvoie tout.
        self.token = token
        self.asleep = False
        self.synced = time.monotonic()
        self.led_sent = None
        self.link.drop()
        self.link.linked = True
        self.link.event = None
        self.menus_reset()
        self.send_config()
        self.link.send('C', SEP.join(encode(p) for p in self.visible()))
        self.cards.clear()
        self.due.clear()
        if self.mirror_until > time.monotonic():
            self.link.send('L', b'1')
        for name in self.visible():
            self.jobs.put(('menu', name))
        self.tick.set()
        with self.changed:
            self.changed.notify_all()

    def menus_reset(self):
        self.menus = {p.id: (p.title, p.menu) for p in self.pages.values()}
        self.rows.clear()
        self.recent.clear()

    def toast(self, text, bad=False):
        self.link.send('T', (b'!' if bad else b'.') + encode(text, 160))

    def busy(self, text='', percent=-1):
        """Message d'attente ; texte vide pour l'enlever."""
        self.busy_shown = bool(text)
        self.link.send('B', b'%d' % percent + SEP + encode(text, 60) if text else b'')

    def back(self):
        self.link.send('G', b'b')

    def home(self):
        self.link.send('G', b'h')

    def show(self, title, lines):
        """Texte à faire défiler."""
        self.link.send('V', ITEM.join([encode(title), *(encode(line, 25) for line in lines)]))

    def qr(self, content, lines):
        matrix = qr_matrix(content)
        size = len(matrix)
        width = (size + 7) // 8 * 2
        rows = b''.join(b'%0*X' % (width, sum(bool(v) << (width * 4 - 1 - x) for x, v in enumerate(row))) for row in matrix)
        # Au-delà de 29 modules, pas de place pour une marge blanche : code inversé.
        self.link.send('Q', SEP.join([b'%d' % size, b'1' if size <= 29 else b'0', rows, *(encode(line, 12) for line in lines)]))

    def control(self, title, lines, run_event):
        """Les gestes de la molette sont transmis à run_event(genre, valeur)."""
        self.remote_run = run_event
        self.link.send('R', ITEM.join([encode(title), *(encode(line, 25) for line in lines)]))

    def send_menu(self, name):
        if name not in self.menus:
            return
        title, build = self.menus[name]
        rows = list(build() or [])
        self.publish(name, title, rows)

    def publish(self, name, title, rows):
        if len(rows) > CHUNK:
            rest = rows[CHUNK - 1:]
            rows = rows[:CHUNK - 1] + [lien(f'Suite ({len(rest)})', lambda: rest, title=title, key='suite')]
        found, out = {}, [encode(name) + SEP + encode(title, 24)]
        for index, row in enumerate(rows):
            key = row.key or hashlib.sha1(row.text.encode()).hexdigest()[:6]
            if key in found:
                key = f'{key}{index}'
            found[key] = row
            extra = row.extra
            if row.menu:
                child = hashlib.sha1(f'{name}/{key}'.encode()).hexdigest()[:8]
                self.menus[child] = row.menu
                extra = child.encode()
            out.append(SEP.join([row.kind.encode() + key.encode(), encode(row.text, 60), encode(row.value, 40), extra]))
        self.rows[name] = found
        self.link.send('M', ITEM.join(out))

    # --- Réception ---

    def on_event(self, kind, parts):
        text = [p.decode('ascii', 'replace') for p in parts]
        if kind == b'o':
            self.jobs.put(('menu', text[0]))
        elif kind in (b'a', b'e'):
            self.jobs.put(('live' if kind == b'e' else 'act', *text))
        elif kind == b'h':
            self.focus = text[0]
            self.due.pop(text[0], None)
            self.tick.set()
        elif kind == b'P':
            self.jobs.put(('off',))
        elif kind == b'j':
            self.light_saved = (time.monotonic(), int(text[0]))
            self.tick.set()
            self.preview['light'] = int(text[0])
            self.bump()
        elif kind == b'k':
            self.remote.put(text[0])

    def on_raw(self, kind, body):
        if kind == b'b':
            if body:
                self.gauge(*map(int, body.split(b',')[:4]))
            else:
                self.battery = None
        elif kind == b'z':
            if self.asleep != (body == b'2'):
                self.asleep = body == b'2'
                self.due.clear()
                self.tick.set()
        elif kind == b'm':
            page = int(body[:1])
            self.mirror[page * 128:page * 128 + 128] = base64.b64decode(body[1:])[:128].ljust(128, b'\0')
            with self.changed:
                self.frames += 1
                self.changed.notify_all()

    # --- Batterie ---

    def gauge(self, millivolts, charge, rate, version):
        now = time.monotonic()
        self.battery = {'volts': millivolts / 1000, 'percent': charge / 10, 'rate': rate * 0.208 if version & 0xfff0 == 0x10 else None}
        if not self.history or now - self.history[-1][0] > 60:
            self.history.append((now, charge / 10))
        low = self.config()['low']
        if low and charge / 10 <= low and millivolts < 3500 and not self.charging():
            self.low_since = self.low_since or now
            if now - self.low_since > 90 and not self.stopping:
                self.stopping = True
                self.jobs.put(('low',))
        else:
            self.low_since = None

    def rate(self):
        """Pourcents par heure, ou None si pas encore connu."""
        if not self.battery:
            return None
        if self.battery['rate'] is not None:
            return self.battery['rate']
        if len(self.history) < 6:
            return None
        first, last = self.history[max(0, len(self.history) - 15)], self.history[-1]
        return (last[1] - first[1]) / ((last[0] - first[0]) / 3600)

    def charging(self):
        rate = self.rate()
        return rate is not None and rate > 1

    def autonomy(self):
        if not self.battery:
            return 'Batterie non lue'
        left = self.suivi.left()
        if left is None:
            return 'Autonomie : calcul...' if self.battery['percent'] < 97 else 'Batterie pleine'
        return ('En charge, plein ' if self.suivi.rate() > 0 else 'Reste environ ') + duration(left)

    # --- Arrêt ---

    def guard(self):
        """Raison de ne pas couper maintenant, ou chaîne vide."""
        if STOP.exists():
            return 'Arrêt verrouillé'
        if self.maj and self.maj.job['state'] == 'run':
            return 'Mise à jour en cours'
        if self.iso.cle.on:
            return 'usb'
        base = str(self.iso.base())
        options = {}
        for line in MOUNTS.read_text().splitlines():
            options[line.split()[1]] = line.split()[3].split(',')
        for path, text in (('/', 'Écriture en cours sur la carte'), ('/boot', 'Écriture en cours sur la carte'), (base, 'Écriture en cours sur les images')):
            if path in options and 'ro' not in options[path]:
                return text
        if any(f.read_bytes().strip() for f in GADGET.glob('*/functions/mass_storage.*/lun.*/file')):
            return 'usb'
        return ''

    def verify(self):
        need(OVERLAY in BOOT.read_text(), 'Coupure automatique non configurée dans /boot/config.txt')
        pin = run('pinctrl', 'get', '17').stdout.split()
        need({'op', 'lo'} <= set(pin), 'Signal de fin (GPIO17) inattendu')

    def power_off(self, eject=False):
        self.verify()
        with contextlib.suppress(Refus):
            self.iso.cle.leave()
        self.suivi.last_words()
        for _ in range(12):
            reason = self.guard()
            if not reason or reason == 'usb':
                break
            time.sleep(1)
        if reason == 'usb':
            if not eject:
                self.publish('eteindre', 'USB utilisé', [
                    info('Une image ou la clé'), info('est branchée au PC.'),
                    action('Éjecter et éteindre', lambda: self.power_off(True))])
                self.link.send('G', b'meteindre')
                return None
            self.busy('Éjection')
            self.eject_all()
            for _ in range(20):
                reason = self.guard()
                if not reason:
                    break
                time.sleep(1)
        need(not reason, reason if reason != 'usb' else 'Le PC garde la clé. Éjecte-la depuis le PC.')
        self.busy()
        os.sync()
        for _ in range(8):
            if self.link.ask('ARM32', 'ARMED32', timeout=0.6, tries=1) is not None:
                break
            time.sleep(0.4)
        else:
            raise Refus("L'écran n'a pas armé la coupure")
        self.stopping = True
        self.link.send('P', b'1' + encode('Arrêt en cours, ne débranche rien'))
        time.sleep(0.4)
        if run('systemctl', 'poweroff').returncode:
            self.link.ask('CANCEL32', 'OK32')
            self.link.send('P')
            self.stopping = False
            raise Refus('Linux a refusé de s\'arrêter')
        return None

    def eject_all(self):
        self.iso.cle.unplug(True)
        mode = self.iso.mode()[0]
        if mode == 'disk':
            self.iso.usb({'on': False, 'force': True})
            self.wait_iso()
        elif mode == 'image':
            self.iso.kvmd('POST', '/msd/set_connected', connected=0)

    def wait_iso(self, files=None):
        files = files or self.iso
        while files.job['state'] == 'run':
            if files.job.get('text'):
                done, total = files.job['done'], files.job['total']
                self.busy(files.job['text'] + (f' {100 * done // total} %' if total else ''))
            time.sleep(0.4)
        job = dict(files.job)
        need(job['state'] != 'error', job.get('message', ''))
        return job.get('message', '')

    def reboot(self):
        reason = self.guard()
        need(reason in ('', 'usb'), reason)
        self.iso.cle.unplug()
        self.suivi.last_words()
        self.link.send('P', b'1' + encode('Redémarrage du Pi'))
        time.sleep(0.4)
        need(run('systemctl', 'reboot').returncode == 0, 'Redémarrage refusé')

    # --- Fils d'exécution ---

    def start(self):
        for work in (self.serial, self.work, self.refresh, self.relay, self.light_led):
            threading.Thread(target=work, daemon=True).start()

    def serial(self):
        while True:
            try:
                need('console=ttyAMA0' not in Path('/proc/cmdline').read_text(), 'Le port série est utilisé par la console Linux')
                self.link.open()
                self.problem = ''
                threading.Thread(target=self.watch_legacy, daemon=True).start()
                self.link.loop()
            except (OSError, Refus, termios.error) as error:
                if self.problem != str(error):
                    print('Écran:', error, flush=True)
                self.problem = str(error)
                self.link.drop()
                if self.link.fd is not None:
                    os.close(self.link.fd)
                    self.link.fd = None
            time.sleep(5)

    def work(self):
        while True:
            job = self.jobs.get()
            if job[0] in ('menu', 'live') and any(j == job for j in list(self.jobs.queue)):
                continue  # La même demande attend déjà plus loin
            self.started = time.monotonic()
            self.tick.set()
            try:
                self.execute(*job)
            except Refus as error:
                self.toast(str(error), True)
            except Exception as error:  # pylint: disable=broad-except
                print('Écran:', job[:3], type(error).__name__, error, flush=True)
                self.toast("L'opération a échoué", True)
            finally:
                self.started = None
                if self.busy_shown:
                    self.busy()

    def execute(self, kind, *args):
        if kind == 'menu':
            if args[0] in self.recent:
                self.recent.remove(args[0])
            self.recent.append(args[0])
            try:
                self.send_menu(args[0])
            except Refus as error:
                self.publish(args[0], self.menus[args[0]][0], [info(str(error))])
        elif kind in ('act', 'live'):
            row = self.rows.get(args[0], {}).get(args[1])
            need(row, 'La liste a changé, réessaie')
            if kind == 'live':
                if row.live:
                    row.live(args[2])
                return
            message = row.run(args[2])
            self.send_recent()
            self.due.clear()
            self.tick.set()
            if isinstance(message, str) and message:
                self.toast(message)
            elif not self.busy_shown:
                self.link.send('B')  # Fin de l'attente affichée par l'écran
        elif kind == 'sync':
            self.send_recent()
        elif kind == 'light':
            self.configure(light=args[0])
        elif kind == 'off':
            self.power_off()
        elif kind == 'low':
            self.toast('Batterie vide, arrêt', True)
            time.sleep(3)
            try:
                self.power_off(True)
            finally:
                self.stopping = False
                self.low_since = None

    def send_recent(self):
        for name in list(self.recent):
            try:
                self.send_menu(name)
            except Refus:
                pass

    # --- Voyant ---

    def measures(self, load):
        used, total = memory()
        temp = heat()
        clock = time.localtime()
        battery = self.battery
        return {'batterie': round(battery['percent']) if battery else None, 'volts': battery['volts'] if battery else None,
                'charge': self.charging(), 'cpu': cpu(load), 'ram': 100 * used // total, 'temp': round(temp) if temp is not None else None,
                'wifi': 'AP' if self.wifi.hotspot else self.level[0], 'usb': self.level[1],
                'heure': clock.tm_hour, 'minute': clock.tm_min, 'seconde': clock.tm_sec, 'compteur': int(time.monotonic() * 2)}

    def led_color(self, c, load):
        """(r, v, b, effet) à pleine intensité."""
        mode = c['led_mode']
        if mode == 'fixe':
            return (*rgb(c['led_color']), c['led_effect'])
        data = self.measures(load)
        if c['led_alert'] and mode != 'script' and data['batterie'] is not None and data['batterie'] <= 15 and not data['charge']:
            return 255, 0, 0, 2
        if mode == 'script':
            before = self.script.error
            color = self.script.ask(self.store().get('led_script') or EXAMPLE, data)
            if self.script.error != before:
                self.bump()
            return color or (0, 0, 0, 0)
        return measure(mode, data)

    def light_led(self):
        load = [0, 0]
        while True:
            seen, wait = self.rev, 30.0
            try:
                c = self.shown()
                if c['led_mode'] != 'script' or not c['led']:
                    self.script.stop()
                    self.script.error = ''
                if not self.link.linked:
                    wait = 1.0
                elif c['led'] and not (c['led_sleep'] and self.asleep):
                    # Une couleur fixe n'a rien à mesurer ; un script est appelé deux fois par seconde.
                    wait = {'script': 0.5, 'fixe': 30.0}.get(c['led_mode'], 2.0)
                    red, green, blue, effect = self.led_color(c, load)
                    if c['led_swap']:
                        red, green = green, red
                    power = (c['led_light'] / 100) ** 1.6
                    color = b'%d,%d,%d,%d,%d' % (*(-(-v * power // 1) for v in (red, green, blue)), effect, c['led_sleep'])
                    if color != self.led_sent:
                        self.led_sent = color
                        self.link.send('W', color)
                elif c['led']:
                    wait = 2.0
            except Exception as error:  # pylint: disable=broad-except
                print('Voyant:', type(error).__name__, error, flush=True)
            with self.changed:
                self.changed.wait_for(lambda: self.rev != seen or self.led_sent is None, wait)  # pylint: disable=cell-var-from-loop
            time.sleep(0.03)

    def refresh(self):
        """Tient les pages à jour. Dort jusqu'à la prochaine échéance ou un évènement."""
        beat = 0.0
        while True:
            now, wait = time.monotonic(), 2.0
            started = self.started
            if started and not self.busy_shown and not self.stopping:
                if now - started > 0.7 and self.link.linked:
                    self.busy('Un instant...')
                else:
                    wait = 0.25
            if self.light_saved:
                if now - self.light_saved[0] > 3:
                    value, self.light_saved = self.light_saved[1], None
                    self.jobs.put(('light', value))
                else:
                    wait = min(wait, 1.0)
            if self.link.linked:
                if self.mirror_until and now > self.mirror_until:
                    self.mirror_until = 0.0
                    self.link.send('L', b'0')
                resting = self.asleep and not self.mirror_until
                try:
                    if now - beat >= (4 if resting else 2):  # Le RP2040 croit la liaison perdue après 6 s
                        beat = now
                        self.link.send('S', self.status())
                    if not resting:
                        wait = min(wait, self.send_due(now))
                except Exception as error:  # pylint: disable=broad-except
                    print('Écran, page:', type(error).__name__, error, flush=True)
            else:
                wait = 0.5
            self.tick.wait(max(0.05, wait))
            self.tick.clear()

    def send_due(self, now):
        """Envoie les pages arrivées à échéance. La page regardée passe d'abord, les autres suivent de loin."""
        nearest = 2.0
        for name in sorted(self.visible(), key=lambda n: n != self.focus):
            page = self.pages[name]
            every = page.every if name == self.focus else max(20, page.every)
            due = self.due.get(name, 0)
            if now >= due:
                self.due[name] = due = now + every
                self.send_card(page)
            nearest = min(nearest, due - now)
        return nearest

    def send_card(self, page):
        try:
            kind, *fields = page.card()
        except Refus as error:
            kind, fields = 'i', [str(error)]
        body = SEP.join([encode(page.id), encode(page.title, 20), kind.encode(), page.icon.encode(), *(encode(f, 40) for f in fields)])
        if self.cards.get(page.id) != body:
            self.cards[page.id] = body
            self.link.send('c', body)

    def status(self):
        level, rssi = -1, None
        if self.wifi.hotspot:
            level = 5
        else:
            if time.monotonic() - self.signal_read > 6 or self.level[0] is None:
                self.signal_read = time.monotonic()
                self.level[0] = self.signal()
            signal = rssi = self.level[0]
            if signal is not None:
                level = 4 if signal > -56 else 3 if signal > -67 else 2 if signal > -76 else 1
        mode = self.iso.mode()[0]
        flag = {'image': 'CD', 'disk': 'USB'}.get(mode, 'USB' if self.iso.cle.on else '')
        self.level = [rssi, flag]
        return SEP.join([time.strftime('%H:%M').encode(), b'%d' % level, flag.encode()])

    def signal(self):
        try:
            found = re.search(r'RSSI=(-\d+)', self.wifi.ask('SIGNAL_POLL'))
            return int(found[1]) if found else None
        except Refus:
            return None

    def relay(self):
        """Gestes transmis au PC : un fil à part, pour rester immédiat."""
        while True:
            value = self.remote.get()
            if self.remote_run:
                try:
                    self.remote_run(value[:1], int(value[1:] or 0))
                except Exception as error:  # pylint: disable=broad-except
                    print('Écran, molette:', type(error).__name__, error, flush=True)

    # --- V3.4 encore en place : l'arrêt par la molette continue de marcher ---

    def watch_legacy(self):
        time.sleep(3)
        gesture, hint, blocked, due, data = Geste(), 'WAIT', 0.0, 0.0, None
        fd = self.link.fd
        while self.link.fd == fd:
            if self.paused.is_set() or self.link.linked:
                time.sleep(1)
                gesture = Geste()
                continue
            now = time.monotonic()
            if now >= due:
                due = now + 2
                used, total = memory()
                temp = heat()
                data = address() or 'Hors ligne', cpu(), round(temp * 10) if temp is not None else -400, used, total
            try:
                answer = self.link.ask('PING3X', 'PONG3X', *data, '-/' + hint, timeout=1, tries=1)
            except OSError:
                return
            if not answer or len(answer) != 9:
                time.sleep(0.5)
                continue
            if self.link.linked:
                continue
            self.legacy = True
            self.version = '3.4'
            volts, charge = int(answer[0]), int(answer[1])
            if volts > 0:
                self.battery = {'volts': volts / 1000, 'percent': charge, 'rate': None}
            now = time.monotonic()
            step = gesture.step(now, answer[4] == '1')
            if step == 'STOP':
                try:
                    self.legacy_off()
                except Refus as error:
                    print('Arrêt bloqué:', error, flush=True)
                    blocked = now + 4
            if now < blocked:
                step, gesture = 'LOCK', Geste()
            hint = step
            time.sleep(0.1)
        self.legacy = False

    def legacy_off(self):
        self.verify()
        reason = self.guard()
        need(not reason, reason)
        os.sync()
        need(self.link.ask('ARM32', 'ARMED32', tries=5) is not None, 'Armement refusé')
        if run('systemctl', 'poweroff').returncode:
            self.link.ask('CANCEL32', 'OK32')

    # --- Mise à jour du RP2040 ---

    def firmware_version(self):
        found = re.search(rb"VER ?= ?b'([\d.]+)'", FIRMWARE.read_bytes())
        return found[1].decode() if found else ''

    def update(self, _data=None):
        need(self.update_job['state'] != 'run', 'Mise à jour déjà en cours')
        need(self.link.linked or self.legacy, "L'écran ne répond pas")
        self.update_job = {'state': 'run', 'text': 'Préparation', 'done': 0}
        threading.Thread(target=self.flash, args=(FIRMWARE.read_bytes(),), daemon=True).start()
        return self.state()

    def flash(self, data):
        old = self.legacy
        self.paused.set()
        try:
            time.sleep(1.5 if old else 0)
            digest = hashlib.sha256(data).hexdigest()
            end = time.monotonic() + 90
            if old:
                self.update_job['text'] = 'Maintiens la molette appuyée'
            while self.link.ask('BEGIN32', 'OK32', len(data), digest, timeout=0.6, tries=1) is None:
                need(time.monotonic() < end, "L'écran n'a pas accepté la mise à jour. Garde la molette appuyée au moins 2 secondes.")
                time.sleep(0.2)
            self.update_job['text'] = 'Envoi en cours, tu peux relâcher' if old else 'Envoi en cours'
            size = 32 if old else 256
            for at in range(0, len(data), size):
                need(self.link.ask('DATA32', 'OK32', at, data[at:at + size].hex(), tries=1 if old else 6) is not None, "L'envoi a été interrompu, recommence")
                self.update_job['done'] = 100 * at // len(data)
            answer = self.link.ask('END32', 'SAVED32', timeout=8, tries=1)
            need(answer == [digest], "L'écran n'a pas confirmé la copie, recommence")
            if old:
                text = 'Copie vérifiée. Éteins avec la molette (3 s), attends la coupure, puis rallume.'
            else:
                need(self.link.ask('RELOAD32', 'OK32') is not None, "Copie vérifiée, active au prochain démarrage de l'écran")
                self.link.drop()
                self.trial = False
                self.update_job['text'] = "Démarrage du nouvel écran"
                end = time.monotonic() + 15
                while time.monotonic() < end and not (self.link.linked and self.trial):
                    time.sleep(0.2)
                text = 'Écran mis à jour' if self.link.linked and self.trial else "Copie vérifiée. L'ancienne version est restée active : éteins puis rallume pour essayer la nouvelle."
            self.update_job = {'state': 'done', 'message': text}
        except Exception as error:  # pylint: disable=broad-except
            print('Écran, mise à jour:', type(error).__name__, error, flush=True)
            self.link.ask('CANCEL32', 'OK32', tries=1)
            self.update_job = {'state': 'error', 'message': str(error) if isinstance(error, Refus) else 'La mise à jour a échoué'}
        finally:
            self.paused.clear()

    # --- Interface web ---

    def state(self, _data=None):
        hidden = self.config()['hidden']
        return {'linked': self.link.linked, 'legacy': self.legacy, 'version': self.version, 'trial': self.trial,
                'available': self.firmware_version(), 'problem': self.problem, 'update': self.update_job, 'settings': self.shown(), 'rev': self.rev,
                'led': {'modes': MODES, 'script': self.store().get('led_script') or EXAMPLE, 'example': EXAMPLE, 'error': self.script.error},
                'pages': [{'id': p, 'name': 'Accueil' if p == 'accueil' else self.pages[p].title, 'visible': p == 'accueil' or p not in hidden} for p in self.ordered()],
                'errors': self.errors}

    def check(self, data):
        limits = {'speed': (0, 3), 'led_light': (1, 100), 'led_effect': (0, 3), 'light': (1, 100), 'dim': (0, 3600), 'off': (0, 7200), 'steps': (2, 4), 'low': (0, 30), 'home': (0, 60)}
        values = {}
        for key, value in data.items():
            if key in limits:
                need(type(value) is int and limits[key][0] <= value <= limits[key][1], 'Valeur hors limites')
            else:
                need((key in ('reverse', 'rotate', 'led', 'led_sleep', 'led_alert', 'led_swap') and isinstance(value, bool))
                     or (key == 'led_mode' and value in MODES)
                     or (key == 'led_color' and isinstance(value, str) and re.fullmatch('#[0-9a-f]{6}', value)), 'Réglage inconnu')
            values[key] = value
        return values

    def set(self, data):
        self.configure(**self.check(data))
        self.due.clear()
        self.jobs.put(('sync',))
        return self.state()

    def live(self, data):
        need(set(data) <= set(LIVE), 'Réglage inconnu')
        self.try_out(**self.check(data))
        return {}

    def set_script(self, data):
        code = data.get('code')
        need(isinstance(code, str) and len(code) <= 8000, 'Script trop long (8000 caractères maximum)')
        self.script.code = None  # Relance même un texte identique
        self.save_store('led_script', code)
        self.configure(led=True, led_mode='script')
        time.sleep(1.5)
        return self.state()

    def watch(self, data):
        """Attend un changement : l'écran en direct ne coûte rien quand rien ne bouge."""
        self.screen()
        with self.changed:
            self.changed.wait_for(lambda: self.rev != data.get('rev') or self.frames != data.get('frames'), 6)
        time.sleep(0.06)  # Regroupe les morceaux d'une même image
        return {**self.screen(), 'rev': self.rev, 'frames': self.frames}

    def set_pages(self, data):
        self.arrange(data.get('order'), data.get('hidden'))
        return self.state()

    def screen(self):
        if self.link.linked and self.mirror_until < time.monotonic() + 8:
            if not self.mirror_until:
                self.link.send('L', b'1')
            self.mirror_until = time.monotonic() + 12
        return {'linked': self.link.linked, 'image': base64.b64encode(self.mirror).decode()}

    def inject(self, data):
        need(self.link.linked, "L'écran ne répond pas")
        move = str(data.get('move', ''))
        need(re.fullmatch(r'r-?\d|c|l', move), 'Geste inconnu')
        self.link.send('I', move.encode())
        return {}


def qr_matrix(content):
    import qrcode  # pylint: disable=import-outside-toplevel
    best = None
    for optimize in (0, 4, 6, 10, 20):  # Le découpage le plus compact dépend du texte
        code = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_L, border=0)
        code.add_data(content, optimize=optimize)
        code.make(fit=True)
        matrix = code.get_matrix()
        if best is None or len(matrix) < len(best):
            best = matrix
    return best
