"""Images ISO : fichiers, envois sans fil et mode clé USB.

La partition des images est en exFAT : le Pi la monte pour PiKVM, ou la prête
telle quelle au PC en mode clé USB. Jamais les deux à la fois.
"""
import contextlib
import functools
import hashlib
import json
import os
import pwd
import re
import shutil
import subprocess
import time
from pathlib import Path
from urllib.parse import unquote, urlencode, urlsplit

import exfat
from commun import RUN, Refus, UnixHTTP, need, run, writable, write
from fichiers import JUNK, PARTIAL, Fichiers, mounts

FSTAB = Path('/etc/fstab')
LUN = Path('/sys/kernel/config/usb_gadget/kvmd/functions/mass_storage.usb0/lun.0')
UDC = Path('/sys/class/udc')
EMPTY = RUN / 'vide'   # Vu par PiKVM pendant que le PC tient la partition
VOLUME = RUN / 'volume'


def lun(name, value=None):
    if value is None:
        return (LUN / name).read_text().strip()
    (LUN / name).write_text(value + '\n')
    return value


class Iso(Fichiers):
    def __init__(self, settings, remember=lambda _: None, recent=()):
        super().__init__(settings)
        self.cle = None        # Clé virtuelle : son fichier vit dans ce stockage
        self.disk = None       # Compteurs au passage en mode clé USB
        self.lent = False
        self.problem = ''
        self.found = {}        # Partition des images, une fois trouvée
        self.recent = list(recent)  # Dernières images branchées
        self.remember = remember

    def routes(self):
        return {**super().routes(), '/url': self.from_url, '/hash': self.checksum, '/usb': self.usb, '/replug': self.replug,
                '/format': self.format, '/remount': self.remount}

    @staticmethod
    def lun_flag(name):
        with contextlib.suppress(OSError):
            return lun(name) == '1'
        return False

    # ===== Stockage =====

    @staticmethod
    def entry():
        info = FSTAB.stat()
        return Iso.find_entry((info.st_ino, info.st_mtime_ns))

    @staticmethod
    @functools.lru_cache(1)
    def find_entry(_mark):
        for line in FSTAB.read_text().splitlines():
            fields = line.split()
            if len(fields) == 6 and not line.lstrip().startswith('#') and 'X-kvmd.otgmsd' in fields[3]:
                return line, fields
        raise Refus("PiKVM n'a pas de partition pour les images sur cet appareil")

    def base(self):
        return Path(self.entry()[1][1])

    def device(self):
        source = self.entry()[1][0]
        if self.found.get('source') != source or not os.path.exists(self.found['path']):
            path = source if source.startswith('/') else run('findfs', source).stdout.strip()
            need(path.startswith('/dev/'), 'Partition des images introuvable')
            self.found = {'source': source, 'path': os.path.realpath(path)}
        return self.found['path']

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
        need(self.job['state'] != 'run' or self.job['kind'] in self.STOPPABLE, 'Une opération sur le stockage est en cours')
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
        if self.cle and self.cle.holds():
            return  # Le fichier de la clé virtuelle est ouvert en écriture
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

    def unused(self, path):
        """Refuse de toucher à une image branchée ou en cours d'écriture."""
        attached = self.mode()[1]
        need(not attached or not (Path(attached) == path or path in Path(attached).parents),
             f"« {path.name} » est branché au PC. Éjecte-le d'abord.")
        busy = self.kvmd_uploading()
        need(not busy or not (self.base() / busy == path or path in (self.base() / busy).parents),
             f'« {path.name} » est en cours d\'envoi depuis le menu KVM')

    # ===== Liste =====

    def state(self):
        info = self.mounted()
        mode, attached = self.mode()
        result = {'problem': self.problem, 'mode': mode, 'job': self.job_state(), 'fs': info[1] if info else '', 'files': [], 'partials': [], 'recent': [], 'key': 0,
                  'size': 0, 'free': 0, 'pc': self.pc(), 'cdrom': False, 'image': ''}
        with contextlib.suppress(OSError):
            result['cdrom'] = lun('cdrom') == '1'
        if mode == 'image':
            base = self.base()
            path = Path(attached)
            result['image'] = str(path.relative_to(base)) if base in path.parents else path.name
            self.note(result['image'])
        if mode == 'disk':
            result['disk'] = self.counters()
        elif info:
            stat = os.statvfs(self.base())
            result.update(size=stat.f_blocks * stat.f_frsize, free=stat.f_bavail * stat.f_frsize,
                          files=self.listing(), partials=self.partials())
            known = {f['path'] for f in result['files']}
            result['recent'] = [p for p in self.recent if p in known]
            result['key'] = self.cle.weight() if self.cle else 0
            result['fs'] = 'exfat' if info[1] in ('exfat', 'fuseblk') else info[1]
        return result

    def note(self, image):
        """Garde les dernières images branchées, d'où qu'elles l'aient été."""
        if image and self.recent[:1] != [image]:
            self.recent = [image, *(p for p in self.recent if p != image)][:10]
            self.remember(self.recent)

    def relocate(self, path, target):
        old, new = self.relative(path), self.relative(target)
        super().relocate(path, target)
        moved = [new + p[len(old):] if (p + '/').startswith(old + '/') else p for p in self.recent]
        if moved != self.recent:
            self.recent = moved
            self.remember(moved)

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

    def clean(self):
        days = int(self.settings().get('keep') or 7)
        old = [m for m in (self.base() / PARTIAL).glob('*') if time.time() - m.stat().st_mtime > days * 86400]
        if old:
            with self.lock, self.writing():
                for path in old:
                    path.unlink(missing_ok=True)

    # ===== Vérification et lien =====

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
                need(size - have + self.MARGIN < stat.f_bavail * stat.f_frsize, f'Pas assez de place pour « {name} »')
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
                    need(stat.f_bavail * stat.f_frsize > self.MARGIN, 'Stockage plein')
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
        for _ in range(20):
            if not self.cle or not self.cle.writing_now():
                break
            time.sleep(0.5)
        else:
            raise Refus('Le PC écrit sur la clé USB virtuelle. Attends la fin de la copie.')
        need(run('kvmd-otgconf', '--reset-gadget', timeout=30).returncode == 0, "La prise USB n'a pas pu être reconnectée")
        return {}

    def quiet(self):
        """Personne ne doit utiliser le stockage."""
        need(self.job['state'] != 'run', 'Une autre opération est déjà en cours')
        need(not self.kvmd_uploading(), 'Un envoi est en cours depuis le menu KVM')
        if self.cle:
            self.cle.leave()
        need(not self.uploading(), "Un envoi est en cours. Attends la fin ou annule-le.")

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
            calm = False
            try:
                lending = self.mode()[0] == 'disk'
                if self.job['state'] != 'run':
                    if self.lent and not lending:
                        self.start('usb-off', 'Retour du stockage au Pi', lambda: self.take_back(True, 'Clé éjectée, stockage rendu au Pi'))
                    elif not lending and not self.problem and str(self.base()) in mounts() and not self.mounted():
                        self.start('usb-off', 'Retour du stockage au Pi', lambda: self.take_back(True))
                    elif not lending and self.mounted():
                        mode, path = self.mode()
                        base = str(self.base()) + '/'
                        if mode == 'image' and path.startswith(base):
                            self.note(path[len(base):])
                        self.settle()
                        if time.monotonic() - cleaned > 3600:
                            cleaned = time.monotonic()
                            self.clean()
                    if self.job['state'] != 'run':
                        self.lent = lending
                calm = not lending and not self.last_write and self.job['state'] != 'run'
                if lending:
                    self.counters()
            except Refus:
                pass
            except Exception as error:  # pylint: disable=broad-except
                print('ISO:', type(error).__name__, error, flush=True)
            time.sleep(6 if calm else 2)
