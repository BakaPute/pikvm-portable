"""Images ISO : fichiers, envois sans fil et mode clé USB.

La partition des images est en exFAT : le Pi la monte pour PiKVM, ou la prête
telle quelle au PC en mode clé USB. Jamais les deux à la fois.
"""
import contextlib
import hashlib
import json
import os
import pwd
import re
import shutil
import subprocess
import threading
import time
import unicodedata
from pathlib import Path
from urllib.parse import unquote, urlencode, urlsplit

import exfat
from commun import RUN, Refus, UnixHTTP, need, run, writable, write

FSTAB = Path('/etc/fstab')
LUN = Path('/sys/kernel/config/usb_gadget/kvmd/functions/mass_storage.usb0/lun.0')
UDC = Path('/sys/class/udc')
EMPTY = RUN / 'vide'   # Vu par PiKVM pendant que le PC tient la partition
VOLUME = RUN / 'volume'
PARTIAL = '.envois'
MARGIN = 64 << 20
LIMIT = 5000
# Dossiers créés tout seuls par Windows et macOS sur une clé.
JUNK = ('System Volume Information', '$RECYCLE.BIN', '.Trashes', '.Spotlight-V100', '.fseventsd', '.TemporaryItems')


def mounts():
    """Point de montage -> (source, type, options) ; le dernier monté gagne."""
    result = {}
    for line in Path('/proc/self/mounts').read_text().splitlines():
        source, target, kind, options = line.split()[:4]
        clean = [re.sub(r'\\(\d{3})', lambda m: chr(int(m[1], 8)), v) for v in (source, target)]
        result[clean[1]] = (clean[0], kind, options.split(','))
    return result


def lun(name, value=None):
    if value is None:
        return (LUN / name).read_text().strip()
    (LUN / name).write_text(value + '\n')
    return value


def good_name(name):
    name = unicodedata.normalize('NFC', str(name)).strip()
    need(name and not name.startswith('.') and not name.endswith('.') and len(name.encode('utf-16-le')) <= 400
         and len(name.encode()) <= 240 and name.isprintable() and not re.search(r'[<>:"/\\|?*]', name)
         and name != 'lost+found' and not re.fullmatch(r'(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?', name),
         'Nom invalide : évite < > : " / \\ | ? * et le point au début ou à la fin')
    return name


class Iso:
    def __init__(self, settings):
        self.settings = settings
        self.lock = threading.RLock()
        self.chunks = {}       # Un verrou par envoi en cours
        self.active = {}       # Dernière activité de chaque envoi
        self.writers = 0
        self.last_write = 0.0
        self.job = {'state': 'idle'}
        self.cancelled = threading.Event()
        self.disk = None       # Compteurs au passage en mode clé USB
        self.lent = False
        self.problem = ''

    def routes(self):
        return {'/iso/mkdir': self.mkdir, '/iso/rename': self.rename, '/iso/move': self.move, '/iso/delete': self.delete,
                '/iso/begin': self.begin, '/iso/finish': self.finish, '/iso/drop': self.drop, '/iso/url': self.from_url,
                '/iso/hash': self.checksum, '/iso/cancel': self.cancel, '/iso/usb': self.usb, '/iso/replug': self.replug,
                '/iso/format': self.format, '/iso/remount': self.remount}

    @staticmethod
    def lun_flag(name):
        with contextlib.suppress(OSError):
            return lun(name) == '1'
        return False

    # ===== Stockage =====

    @staticmethod
    def entry():
        for line in FSTAB.read_text().splitlines():
            fields = line.split()
            if len(fields) == 6 and not line.lstrip().startswith('#') and 'X-kvmd.otgmsd' in fields[3]:
                return line, fields
        raise Refus("PiKVM n'a pas de partition pour les images sur cet appareil")

    def base(self):
        return Path(self.entry()[1][1])

    def device(self):
        source = self.entry()[1][0]
        path = source if source.startswith('/') else run('findfs', source).stdout.strip()
        need(path.startswith('/dev/'), 'Partition des images introuvable')
        return os.path.realpath(path)

    def mounted(self):
        """(source, type, options) si la vraie partition est montée."""
        info = mounts().get(str(self.base()))
        return info if info and info[0].startswith('/dev/') else None

    def mode(self):
        """none, image (PiKVM présente une image) ou disk (clé USB)."""
        try:
            path = lun('file')
        except OSError:
            return 'none', ''
        if not path:
            return 'none', ''
        path = os.path.normpath(path)
        return ('disk' if path.startswith('/dev/') and path == self.device() else 'image'), path

    def ready(self):
        need(self.mode()[0] != 'disk', "Le PC utilise la clé USB. Termine d'abord ce mode.")
        need(self.job['state'] != 'run' or self.job['kind'] in ('hash', 'url'), 'Une opération sur le stockage est en cours')
        need(self.mounted(), "Le stockage des images n'est pas disponible")
        return self.base()

    @contextlib.contextmanager
    def writing(self):
        with self.lock:
            base = self.ready()
            if 'ro' in self.mounted()[2]:
                result = run('mount', '-o', 'remount,rw', str(base))
                need(result.returncode == 0, "Impossible d'écrire sur le stockage des images")
            self.writers += 1
        try:
            yield base
        finally:
            with self.lock:
                self.writers -= 1
                self.last_write = time.monotonic()

    def settle(self, delay=5):
        """Repasse en lecture seule après usage (la molette l'exige pour éteindre)."""
        with self.lock:
            if self.last_write and not self.writers and time.monotonic() - self.last_write > delay and self.mounted():
                # Refusé sans dommage si PiKVM écrit lui-même au même moment.
                if run('mount', '-o', 'remount,ro', str(self.base()), timeout=120).returncode == 0:
                    self.last_write = 0.0

    def own(self, path):
        """Sur ext4, les fichiers doivent appartenir à PiKVM."""
        if self.mounted()[1] == 'ext4':
            user = pwd.getpwnam('kvmd')
            os.chown(path, user.pw_uid, user.pw_gid)
            os.chmod(path, 0o755 if path.is_dir() else 0o644)

    # ===== Chemins =====

    def resolve(self, name, folder=False):
        parts = str(name).split('/') if name else []
        need(all(p and not p.startswith('.') and '\0' not in p for p in parts) and (parts or folder), 'Chemin invalide')
        base = self.base()
        path = base.joinpath(*parts)
        need(os.path.realpath(path) == str(path), 'Chemin invalide')
        need(path.exists(), 'Élément introuvable, la liste a changé')
        need(not folder or path.is_dir(), 'Dossier introuvable')
        return path

    def relative(self, path):
        return str(path.relative_to(self.base()))

    @staticmethod
    def marker(path):
        return path.with_name(f'.__{path.name}.incomplete')

    def unused(self, path):
        """Refuse de toucher à une image branchée ou en cours d'écriture."""
        attached = self.mode()[1]
        need(not attached or not (Path(attached) == path or path in Path(attached).parents),
             f"« {path.name} » est branché au PC. Éjecte-le d'abord.")
        busy = self.kvmd_uploading()
        need(not busy or not (self.base() / busy == path or path in (self.base() / busy).parents),
             f'« {path.name} » est en cours d\'envoi depuis le menu KVM')

    # ===== Liste =====

    def listing(self):
        base, rows = self.base(), []

        def walk(folder, prefix):
            with os.scandir(folder) as items:
                for item in items:
                    if item.name.startswith('.') or item.name in JUNK or item.name == 'lost+found' or len(rows) >= LIMIT:
                        continue
                    with contextlib.suppress(OSError):
                        if item.is_dir(follow_symlinks=False):
                            rows.append({'path': prefix + item.name, 'dir': True})
                            walk(item.path, prefix + item.name + '/')
                        elif item.is_file(follow_symlinks=False):
                            stat = item.stat()
                            rows.append({'path': prefix + item.name, 'dir': False, 'size': stat.st_size, 'time': int(stat.st_mtime),
                                         'incomplete': os.path.exists(os.path.join(folder, f'.__{item.name}.incomplete'))})
        walk(base, '')
        return rows

    def partials(self):
        rows = []
        for meta in (self.base() / PARTIAL).glob('*.json'):
            with contextlib.suppress(OSError, ValueError, KeyError):
                data = json.loads(meta.read_text())
                part = meta.with_suffix('.part')
                rows.append({'id': meta.stem, 'name': data['name'], 'dir': data['dir'], 'size': data['size'],
                             'offset': part.stat().st_size if part.exists() else 0,
                             'active': time.monotonic() - self.active.get(meta.stem, -99) < 30})
        return rows

    def state(self):
        info = self.mounted()
        mode, attached = self.mode()
        job = dict(self.job)
        if job['state'] in ('done', 'error') and time.monotonic() - job['ended'] > 600:
            job = {'state': 'idle'}
        job.pop('ended', None)
        result = {'problem': self.problem, 'mode': mode, 'job': job, 'fs': info[1] if info else '', 'files': [], 'partials': [],
                  'size': 0, 'free': 0, 'pc': self.pc(), 'cdrom': False, 'image': ''}
        with contextlib.suppress(OSError):
            result['cdrom'] = lun('cdrom') == '1'
        if mode == 'image':
            base = self.base()
            path = Path(attached)
            result['image'] = str(path.relative_to(base)) if base in path.parents else path.name
        if mode == 'disk':
            result['disk'] = self.counters()
        elif info:
            stat = os.statvfs(self.base())
            result.update(size=stat.f_blocks * stat.f_frsize, free=stat.f_bavail * stat.f_frsize,
                          files=self.listing(), partials=self.partials())
            result['fs'] = 'exfat' if info[1] in ('exfat', 'fuseblk') else info[1]
        return result

    @staticmethod
    def pc():
        with contextlib.suppress(OSError):
            return any(p.read_text().strip() == 'configured' for p in UDC.glob('*/state'))
        return False

    def download(self, name):
        self.ready()
        path = self.resolve(name)
        need(path.is_file(), 'Seuls les fichiers peuvent être téléchargés')
        return self.relative(path), path.name

    # ===== Rangement =====

    def mkdir(self, data):
        with self.lock, self.writing():
            path = self.resolve(data.get('dir', ''), folder=True) / good_name(data.get('name', ''))
            need(not path.exists(), 'Ce nom existe déjà ici')
            path.mkdir()
            self.own(path)
        return self.state()

    def relocate(self, path, target):
        marker = self.marker(path)
        if target.exists():  # Seule la casse change : exFAT exige deux étapes
            step = path.with_name(f'.__{path.name}.casse')
            os.rename(path, step)
            path = step
        os.rename(path, target)
        if marker.exists():
            os.rename(marker, self.marker(target))

    def rename(self, data):
        with self.lock, self.writing():
            path = self.resolve(data.get('path'))
            self.unused(path)
            target = path.with_name(good_name(data.get('name', '')))
            # exFAT ignore la casse : renommer « a.iso » en « A.iso » reste permis.
            same = target.name.casefold() == path.name.casefold()
            need(target.name not in os.listdir(path.parent) and (same or not target.exists()), 'Ce nom existe déjà ici')
            self.relocate(path, target)
        return self.state()

    def move(self, data):
        with self.lock, self.writing():
            folder = self.resolve(data.get('dir', ''), folder=True)
            paths = [self.resolve(p) for p in data.get('paths') or []]
            need(paths, 'Rien à déplacer')
            for path in paths:
                self.unused(path)
                need(folder != path and path not in folder.parents, f'« {path.name} » ne peut pas aller dans lui-même')
                need(path.parent == folder or not (folder / path.name).exists(), f'« {path.name} » existe déjà dans ce dossier')
            need(len({p.name.casefold() for p in paths}) == len(paths), 'Deux éléments choisis ont le même nom')
            for path in paths:
                if path.parent != folder:
                    self.relocate(path, folder / path.name)
        return self.state()

    def delete(self, data):
        with self.lock, self.writing():
            paths = [self.resolve(p) for p in data.get('paths') or []]
            need(paths, 'Rien à supprimer')
            for path in paths:
                self.unused(path)
            for path in paths:
                if not path.exists():
                    continue  # Déjà parti avec son dossier
                if path.is_dir():
                    shutil.rmtree(path)
                else:
                    path.unlink()
                    self.marker(path).unlink(missing_ok=True)
        return self.state()

    # ===== Envoi depuis le navigateur, reprise possible =====

    def target(self, data):
        folder = [good_name(p) for p in str(data.get('dir', '')).split('/') if p]
        name = good_name(data.get('name', ''))
        path = self.base().joinpath(*folder, name)
        need(not path.exists(), f'« {name} » existe déjà dans ce dossier')
        return '/'.join(folder), name

    def begin(self, data):
        size = data.get('size')
        need(isinstance(size, int) and size > 0, 'Fichier vide')
        folder, name = self.target(data)
        key = hashlib.sha256(json.dumps([folder, name, size, data.get('stamp')]).encode()).hexdigest()[:20]
        with self.lock, self.writing() as base:
            store = base / PARTIAL
            store.mkdir(exist_ok=True)
            part = store / f'{key}.part'
            offset = part.stat().st_size if part.exists() else 0
            stat = os.statvfs(base)
            need(size - offset + MARGIN < stat.f_bavail * stat.f_frsize, f'Pas assez de place pour « {name} »')
            write(store / f'{key}.json', json.dumps({'name': name, 'dir': folder, 'size': size}))
            part.touch()
            self.active[key] = time.monotonic()
        return {'id': key, 'offset': offset}

    def pieces(self, key):
        need(re.fullmatch(r'[0-9a-f]{20}', str(key)), 'Envoi inconnu')
        store = self.base() / PARTIAL
        meta = store / f'{key}.json'
        need(meta.exists(), 'Envoi introuvable, recommence')
        return json.loads(meta.read_text()), meta, store / f'{key}.part'

    def chunk(self, query, stream, length):
        key = query.get('id')
        need(str(query.get('offset', '')).isdigit() and 0 < length <= 64 << 20, 'Envoi invalide')
        guard = self.chunks.setdefault(key, threading.Lock())
        need(guard.acquire(timeout=20), 'Cet envoi est déjà en cours ailleurs')  # pylint: disable=consider-using-with
        try:
            with self.writing():
                data, _, part = self.pieces(key)
                with open(part, 'ab') as file:
                    offset = file.tell()
                    wanted = int(query['offset']) == offset and offset + length <= data['size']
                    try:
                        while length:
                            block = stream.read(min(length, 1 << 18))
                            if not block:
                                raise Refus('Envoi interrompu')
                            length -= len(block)
                            if wanted:
                                file.write(block)
                                offset += len(block)
                            self.active[key] = time.monotonic()
                    except OSError as error:  # Wi-Fi coupé : ce qui est arrivé est gardé
                        raise Refus('Envoi interrompu') from error
                    finally:
                        file.flush()
                        os.fsync(file.fileno())
                        # Libère la mémoire : le Pi n'a que 512 Mo.
                        os.posix_fadvise(file.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
            return {'offset': offset}
        finally:
            guard.release()

    def publish(self, part, folder, name):
        """Met un fichier complet à sa place, d'un seul coup."""
        path = self.base()
        for piece in filter(None, folder.split('/')):
            path = path / piece
            if not path.exists():
                path.mkdir()
                self.own(path)
        need(not (path / name).exists(), f'« {name} » existe déjà dans ce dossier')
        self.own(part)
        os.rename(part, path / name)

    def finish(self, data):
        with self.lock, self.writing():
            meta, meta_path, part = self.pieces(data.get('id'))
            need(part.stat().st_size == meta['size'], "L'envoi n'est pas complet")
            self.publish(part, meta['dir'], meta['name'])
            meta_path.unlink()
            self.active.pop(data['id'], None)
        return self.state()

    def drop(self, data):
        with self.lock, self.writing():
            _, meta_path, part = self.pieces(data.get('id'))
            meta_path.unlink()
            part.unlink(missing_ok=True)
            self.active.pop(data['id'], None)
        return self.state()

    def clean(self):
        days = int(self.settings().get('keep') or 7)
        old = [m for m in (self.base() / PARTIAL).glob('*') if time.time() - m.stat().st_mtime > days * 86400]
        if old:
            with self.lock, self.writing():
                for path in old:
                    path.unlink(missing_ok=True)

    # ===== Tâches longues, une à la fois =====

    def start(self, kind, text, work, **extra):
        with self.lock:
            need(self.job['state'] != 'run', 'Une autre opération est déjà en cours')
            self.cancelled.clear()
            self.job = {'state': 'run', 'kind': kind, 'text': text, 'done': 0, 'total': 0, **extra}
        threading.Thread(target=self.work, args=(kind, work), daemon=True).start()
        return self.state()

    def work(self, kind, work):
        try:
            message, extra = work()
            self.job = {'state': 'done', 'kind': kind, 'message': message, 'ended': time.monotonic(), **extra}
        except Exception as error:  # pylint: disable=broad-except
            print('ISO:', kind, type(error).__name__, error, flush=True)
            text = str(error) if isinstance(error, Refus) else "L'opération a échoué"
            self.job = {'state': 'error', 'kind': kind, 'message': text, 'ended': time.monotonic()}

    def step(self, text):
        self.job['text'] = text

    def cancel(self, _data):
        if self.job['state'] == 'run':
            need(self.job['kind'] in ('hash', 'url'), 'Cette opération ne peut pas être interrompue')
            self.cancelled.set()
        else:
            self.job = {'state': 'idle'}
        return self.state()

    def checksum(self, data):
        self.ready()
        path = self.resolve(data.get('path'))
        need(path.is_file(), 'Choisis un fichier')

        def work():
            digest = hashlib.sha256()
            self.job['total'] = path.stat().st_size
            with open(path, 'rb', buffering=0) as file:
                while block := file.read(1 << 20):
                    need(not self.cancelled.is_set(), 'Vérification annulée')
                    digest.update(block)
                    self.job['done'] += len(block)
                    os.posix_fadvise(file.fileno(), 0, self.job['done'], os.POSIX_FADV_DONTNEED)
            return f'Empreinte de « {path.name} »', {'sha256': digest.hexdigest(), 'path': data['path']}
        return self.start('hash', f'Calcul de l\'empreinte de « {path.name} »', work)

    def from_url(self, data):
        self.ready()
        url = str(data.get('url', '')).strip()
        need(re.match(r'https?://[^/\s]+', url) and len(url) < 4000 and url.isprintable() and ' ' not in url, 'Lien invalide')
        curl = ['curl', '-fsSL', '--globoff', '--proto', '=http,https', '--connect-timeout', '20']
        probe = run(*curl, '-I', '-o', '/dev/null', '-w', '%{url_effective}\n%header{content-length}\n%header{content-disposition}',
                    '--url', url, timeout=60).stdout.split('\n')
        name = str(data.get('name', '')).strip()
        if not name:
            found = re.search(r'filename="?([^";]+)', probe[2] if len(probe) > 2 else '')
            name = found[1] if found else unquote(urlsplit(probe[0] or url).path.rsplit('/', 1)[-1])
        size = int(probe[1]) if len(probe) > 1 and probe[1].strip().isdigit() else 0
        folder, name = self.target({'dir': data.get('dir', ''), 'name': name})
        key = hashlib.sha256(url.encode()).hexdigest()[:20]

        def work():
            with self.writing() as base:
                (base / PARTIAL).mkdir(exist_ok=True)
                part = base / PARTIAL / f'url-{key}.part'
                stat = os.statvfs(base)
                have = part.stat().st_size if part.exists() else 0
                need(size - have + MARGIN < stat.f_bavail * stat.f_frsize, f'Pas assez de place pour « {name} »')
                self.job['total'] = size
                code = 1
                for _ in range(5):
                    code, error = self.fetch([*curl, '-C', '-', '--speed-limit', '1', '--speed-time', '60', '-o', str(part), '--url', url], part)
                    if code == 33:  # Ce serveur ne sait pas reprendre
                        part.unlink(missing_ok=True)
                    if code == 0 or code in (3, 6, 22, 23):
                        break
                    time.sleep(3)
                need(code == 0 and part.exists(), f'Téléchargement impossible : {error}')
                need(not size or part.stat().st_size == size, 'Le fichier reçu est incomplet')
                with self.lock:
                    self.publish(part, folder, name)
            return f'« {name} » téléchargé', {}
        return self.start('url', f'Téléchargement de « {name} »', work)

    def fetch(self, command, part):
        with subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True) as process:
            try:
                while process.poll() is None:
                    self.cancelled.wait(1)
                    need(not self.cancelled.is_set(), 'Téléchargement annulé')
                    stat = os.statvfs(part.parent)
                    need(stat.f_bavail * stat.f_frsize > MARGIN, 'Stockage plein')
                    if part.exists():
                        self.job['done'] = part.stat().st_size
            except Refus:
                process.kill()
                process.wait()
                if self.cancelled.is_set():
                    part.unlink(missing_ok=True)
                raise
            error = process.stderr.read().strip().splitlines()
        return process.returncode, re.sub(r'^curl: \(\d+\) ', '', error[-1]) if error else 'erreur inconnue'

    # ===== PiKVM =====

    @staticmethod
    def kvmd(method, path, **params):
        conn = UnixHTTP('localhost')
        try:
            conn.request(method, path + ('?' + urlencode(params) if params else ''))
            answer = conn.getresponse()
            data = json.loads(answer.read() or b'{}')
            return data.get('result') if answer.status == 200 else None
        except (OSError, ValueError):
            return None
        finally:
            conn.close()

    def kvmd_uploading(self):
        storage = (self.kvmd('GET', '/msd') or {}).get('storage') or {}
        return next((storage[k]['name'] for k in ('uploading', 'downloading') if storage.get(k)), '')

    # ===== Prise USB =====

    def replug(self, _data=None):
        """Débranche et rebranche la prise, vu du PC (clavier et souris compris)."""
        need(run('kvmd-otgconf', '--reset-gadget', timeout=30).returncode == 0, "La prise USB n'a pas pu être reconnectée")
        return {}

    def quiet(self):
        """Personne ne doit utiliser le stockage."""
        need(self.job['state'] != 'run', 'Une autre opération est déjà en cours')
        need(not self.writers and all(time.monotonic() - t > 30 for t in self.active.values()), "Un envoi est en cours. Attends la fin ou annule-le.")
        need(not self.kvmd_uploading(), 'Un envoi est en cours depuis le menu KVM')

    def release(self):
        """Démonte vraiment la partition, sans que PiKVM ne perde le fil."""
        base = str(self.base())
        device = self.device()
        info = mounts()
        for path in (EMPTY, VOLUME):
            path.mkdir(exist_ok=True)
        if str(EMPTY) not in info:
            # Un tmpfs à part : PiKVM peut le remonter en lecture seule sans toucher à /run.
            need(run('mount', '-t', 'tmpfs', '-o', 'size=64k,mode=755,nodev,nosuid,noexec', 'portable-vide', str(EMPTY)).returncode == 0,
                 'Préparation impossible')
        if self.mounted():
            os.sync()
            run('mount', '--bind', base, str(VOLUME))
            for _ in range(5):
                if run('umount', base, timeout=120).returncode == 0:
                    break
                time.sleep(1)
            else:
                run('umount', str(VOLUME))
                raise Refus('Le stockage est encore utilisé par PiKVM. Réessaie dans un instant.')
        if str(self.base()) not in mounts():
            run('mount', '--bind', str(EMPTY), base)
        if str(VOLUME) in mounts():
            run('umount', str(VOLUME), timeout=120)  # PiKVM relit alors le dossier vide
        for _ in range(10):
            try:
                os.close(os.open(device, os.O_RDWR | os.O_EXCL))  # Échoue tant que quelqu'un la tient
                return device
            except OSError:
                time.sleep(1)
        self.restore()
        raise Refus('Le stockage est encore utilisé. Rien n\'a été changé.')

    def restore(self):
        """Rend la partition au Pi et prévient PiKVM."""
        base = str(self.base())
        while base in mounts() and not self.mounted():
            if run('umount', base).returncode:
                break
        if not self.mounted():
            result = run('mount', base, timeout=120)
            if result.returncode:
                self.problem = 'La partition des images ne peut pas être lue : ' + (result.stderr.strip().splitlines() or ['erreur'])[-1]
                raise Refus(self.problem)
        self.problem = ''
        if str(EMPTY) in mounts():
            run('mount', '-o', 'remount,rw', str(EMPTY))
            with contextlib.suppress(OSError):
                (EMPTY / 'reveil').touch()  # PiKVM surveille encore ce dossier
                (EMPTY / 'reveil').unlink()
        self.kvmd('POST', '/msd/set_params', image='')

    def remount(self, _data):
        need(self.mode()[0] != 'disk', "Le PC utilise la clé USB. Termine d'abord ce mode.")
        self.quiet()
        return self.start('usb-off', 'Lecture du stockage', lambda: (self.restore(), ('Stockage disponible', {}))[1])

    def usb(self, data):
        if data.get('on'):
            need(self.mounted(), "Le stockage des images n'est pas disponible")
            need(self.mounted()[1] in ('exfat', 'fuseblk'), "Prépare d'abord le stockage pour le PC")
            self.quiet()
            mode, _ = self.mode()
            need(mode != 'disk', 'Le mode clé USB est déjà actif')
            need(mode == 'none' or data.get('eject'), "Une image est branchée au PC. Éjecte-la d'abord.")
            return self.start('usb-on', 'Passage en clé USB', self.lend)
        need(self.mode()[0] == 'disk', "Le mode clé USB n'est pas actif")
        need(data.get('force') or self.counters()['idle'] >= 5, 'Le PC écrit encore sur la clé. Attends quelques secondes.')
        return self.start('usb-off', 'Retour du stockage au Pi', lambda: self.take_back(bool(data.get('force'))))

    def lend(self):
        values = self.settings()
        if self.mode()[0] == 'image' and self.kvmd('POST', '/msd/set_connected', connected=0) is None:
            lun('forced_eject', '')
        device = self.release()
        try:
            was_cdrom = lun('cdrom') == '1'
            lun('cdrom', '0')
            lun('ro', '1' if values.get('readonly') else '0')
            lun('file', device)
            need(self.mode()[0] == 'disk', "La prise USB n'a pas accepté la clé")
        except (OSError, Refus) as error:
            with contextlib.suppress(OSError):
                lun('forced_eject', '')
            self.restore()
            raise Refus("La prise USB n'a pas accepté la clé. Rien n'a été changé.") from error
        self.disk = {'start': self.sectors(), 'last': self.sectors(), 'at': time.monotonic() - 60}
        if was_cdrom and values.get('replug', True):
            self.step('Reconnexion de la prise USB')
            with contextlib.suppress(Refus, OSError, subprocess.SubprocessError):
                self.replug()
        return 'Le PC voit maintenant la clé USB', {}

    def take_back(self, force, message='Stockage rendu au Pi'):
        if lun('file'):
            try:
                lun('forced_eject' if force else 'file', '')
            except OSError as error:
                raise Refus("Le PC garde la clé verrouillée. Éjecte-la d'abord depuis le PC.") from error
        self.disk = None
        self.lent = False
        time.sleep(1)
        self.restore()
        self.tidy()
        return message, {}

    def tidy(self):
        """Retire ce que Windows et macOS ajoutent tout seuls."""
        base = self.base()
        junk = [base / name for name in JUNK if (base / name).exists()] + list(base.glob('._*'))
        if junk:
            with contextlib.suppress(OSError, Refus):
                if 'ro' in self.mounted()[2]:
                    run('mount', '-o', 'remount,rw', str(base))
                self.last_write = time.monotonic()
                for path in junk:
                    if path.is_dir():
                        shutil.rmtree(path, ignore_errors=True)
                    else:
                        path.unlink(missing_ok=True)

    def sectors(self):
        values = Path('/sys/class/block', os.path.basename(self.device()), 'stat').read_text().split()
        return int(values[2]), int(values[6])

    def counters(self):
        now = self.sectors()
        if self.disk is None:  # Service relancé pendant le mode clé USB
            self.disk = {'start': now, 'last': now, 'at': time.monotonic()}
        if now[1] != self.disk['last'][1]:
            self.disk.update(last=now, at=time.monotonic())
        return {'read': (now[0] - self.disk['start'][0]) * 512, 'written': (now[1] - self.disk['start'][1]) * 512,
                'idle': int(time.monotonic() - self.disk['at'])}

    # ===== Préparation en exFAT =====

    def rehearse(self, options):
        """Essai complet sur un petit volume en mémoire, avant de toucher à la carte."""
        run('modprobe', 'exfat')
        image, folder, loop = RUN / 'essai.img', RUN / 'essai', ''
        folder.mkdir(exist_ok=True)
        try:
            with open(image, 'wb') as file:
                file.truncate(16 << 20)
            exfat.make(image)
            loop = run('losetup', '--find', '--show', str(image)).stdout.strip()
            test = folder / 'Déjà vu.txt'
            for turn in range(2):
                result = run('mount', '-t', 'exfat', '-o', options, loop, str(folder))
                need(result.returncode == 0, "Ce système ne sait pas lire exFAT, rien n'a été effacé. Redémarre le Pi puis réessaie.")
                if turn == 0:  # Même enchaînement que PiKVM à chaque écriture
                    steps = run('mount', '-o', 'remount,rw', str(folder)).returncode
                    test.write_text('ok')
                    steps += run('mount', '-o', 'remount,ro', str(folder)).returncode
                    need(steps == 0, "L'essai exFAT a échoué, rien n'a été effacé")
                same = test.read_text() == 'ok'
                need(run('umount', str(folder)).returncode == 0 and same, "L'essai exFAT a échoué, rien n'a été effacé")
        finally:
            if str(folder) in mounts():
                run('umount', str(folder))
            if loop:
                run('losetup', '-d', loop)
            image.unlink(missing_ok=True)

    def format(self, data):
        need(data.get('confirm') == 'EFFACER', 'Confirmation manquante')
        need(self.mode()[0] == 'none', "Une image est branchée au PC. Éjecte-la d'abord.")
        self.quiet()
        return self.start('format', 'Vérification du système', self.convert)

    def convert(self):
        line, fields = self.entry()
        device = self.device()
        part = run('blkid', '-c', '/dev/null', '-s', 'PARTUUID', '-o', 'value', device).stdout.strip()
        user = pwd.getpwnam('kvmd')
        drop = ('uid=', 'gid=', 'umask=', 'x-systemd.device-timeout=')
        options = [o for o in fields[3].split(',') if o != 'nofail' and not o.startswith(drop)]
        # nofail : une clé abîmée ou reformatée par un PC ne doit jamais bloquer le démarrage.
        options += ['nofail', 'x-systemd.device-timeout=15', f'uid={user.pw_uid}', f'gid={user.pw_gid}', 'umask=022']
        new = '  '.join((f'PARTUUID={part}' if part else device, fields[1], 'exfat', ','.join(options), '0', '0'))
        self.rehearse(','.join(o for o in options if not o.startswith(('x-', 'X-')) and o != 'nofail'))
        self.step('Libération du stockage')
        self.release()
        try:
            text = FSTAB.read_text()
            backup = FSTAB.with_name('fstab.portable-orig')
            with writable():
                if not backup.exists():
                    write(backup, text)
                write(FSTAB, text.replace(line, new))
        except BaseException:
            self.restore()
            raise
        self.step('Formatage')
        exfat.make(device)
        run('udevadm', 'trigger', '--settle', '--action=change', device)
        run('systemctl', 'daemon-reload')
        self.step('Vérification')
        self.restore()
        with self.lock:
            run('mount', '-o', 'remount,rw', fields[1])
            self.last_write = time.monotonic()
            probe = Path(fields[1]) / '.essai'
            probe.write_text('ok')
            need(probe.read_text() == 'ok', "Le nouveau stockage ne s'écrit pas correctement")
            probe.unlink()
        return 'Le stockage est prêt pour le mode clé USB', {}

    # ===== Surveillance =====

    def watch(self):
        cleaned = -1e9
        while True:
            try:
                lending = self.mode()[0] == 'disk'
                if self.job['state'] != 'run':
                    if self.lent and not lending:
                        self.start('usb-off', 'Retour du stockage au Pi', lambda: self.take_back(True, 'Clé éjectée, stockage rendu au Pi'))
                    elif not lending and not self.problem and str(self.base()) in mounts() and not self.mounted():
                        self.start('usb-off', 'Retour du stockage au Pi', lambda: self.take_back(True))
                    elif not lending and self.mounted():
                        self.settle()
                        if time.monotonic() - cleaned > 3600:
                            cleaned = time.monotonic()
                            self.clean()
                    if self.job['state'] != 'run':
                        self.lent = lending
                if lending:
                    self.counters()
            except Refus:
                pass
            except Exception as error:  # pylint: disable=broad-except
                print('ISO:', type(error).__name__, error, flush=True)
            time.sleep(2)
