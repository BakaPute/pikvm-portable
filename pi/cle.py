"""Clé USB virtuelle, à côté du KVM et des images ISO.

La clé est un fichier de taille fixe, rangé dans le stockage des images. PiKVM
la présente au PC par un second lecteur USB. Branchée au PC, elle reste lisible
ici, mais seul le PC y écrit. Débranchée, seul le Pi y écrit.
"""
import contextlib
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

import exfat
import iso as images
from commun import RUN, Refus, need, run, writable, write
from fichiers import PARTIAL, Fichiers, mounts

MOUNT = RUN / 'cle'
BOOTED = RUN / 'cle.vu'  # Le branchement automatique n'a lieu qu'une fois par démarrage
OVERRIDE = Path('/etc/kvmd/override.d/0101-portable-cle.yaml')
CONFIG = '''# Écrit par l'interface Portable : lecteur de la clé USB virtuelle
otg:
    devices:
        drives:
            enabled: true
'''
NAMED = '''            default:
                inquiry_string:
                    flash:
                        product: Cle USB
'''
STORE = '.cle'
START = 1 << 20          # Début de la partition dans le fichier
GIGA = 1 << 30
SIZES = (GIGA // 2, GIGA, 2 * GIGA, 4 * GIGA, 8 * GIGA, 16 * GIGA, 32 * GIGA)
QUIET = 2                # Secondes sans écriture du PC avant de relire la clé
KINDS = {b'EXFAT   ': 'exfat', b'NTFS    ': 'ntfs3'}


def volume(path):
    """(format, début, taille) du système de fichiers contenu dans la clé."""
    def kind(offset):
        file.seek(offset)
        head = file.read(512)
        if head[3:11] in KINDS:
            return KINDS[head[3:11]]
        return 'vfat' if head[0x52:0x57] == b'FAT32' or head[0x36:0x39] == b'FAT' else ''
    with open(path, 'rb') as file:
        size = os.fstat(file.fileno()).st_size
        if kind(0):
            return kind(0), 0, size
        file.seek(0)
        table = file.read(34 * 512)
        found = []
        if table[510:512] == b'\x55\xaa':
            for at in range(446, 510, 16):
                if table[at + 4] == 0xee:  # GPT, si le PC a refait la clé lui-même
                    for entry in range(1024, 34 * 512, 128):
                        first, last = (int.from_bytes(table[entry + i:entry + i + 8], 'little') for i in (32, 40))
                        found.append((last - first + 1, first) if any(table[entry:entry + 16]) else (0, 0))
                elif table[at + 4]:
                    found.append((int.from_bytes(table[at + 12:at + 16], 'little'), int.from_bytes(table[at + 8:at + 12], 'little')))
        for length, first in sorted(found, reverse=True):
            if first and length and (first + length) * 512 <= size and kind(first * 512):
                return kind(first * 512), first * 512, length * 512
    raise Refus("Le PC a donné à la clé un format que le Pi ne sait pas lire. Récupère tes fichiers sur le PC, puis efface la clé ici.")


class Cle(Fichiers):
    MARGIN = 1 << 20
    SMALLEST = 0
    STOPPABLE = ('cle',)

    def __init__(self, settings, iso):
        super().__init__(settings)
        self.iso = iso
        self.on = False          # Vu par le PC
        self.locked = False      # Le PC ne peut que lire
        self.opened = ''         # '', 'ro' ou 'rw' : monté ici
        self.loop = ''
        self.used = 0.0
        self.cache = None        # Dernière liste lue, avec sa marque
        self.mark = None         # Date d'écriture du fichier, et moment où elle a changé
        self.changed = -60.0
        self.nudge = threading.Event()  # Surveillance plus serrée dès que la clé sert

    def routes(self):
        return {**super().routes(), '/create': self.create, '/erase': self.erase, '/attach': self.attach}

    # ===== Le fichier de la clé =====

    @property
    def image(self):
        return self.iso.base() / STORE / 'cle.img'

    def weight(self):
        with contextlib.suppress(OSError, Refus):
            return self.image.stat().st_size
        return 0

    def base(self):
        return MOUNT

    @property
    def lun(self):
        return images.LUN.parents[1] / 'mass_storage.usb1' / 'lun.0'

    def drive(self):
        """Le second lecteur existe et fait partie de la prise."""
        gadget = images.LUN.parents[2]
        return self.lun.is_dir() and any(gadget.glob('configs/*/mass_storage.usb1'))

    def attached(self):
        with contextlib.suppress(OSError):
            return bool((self.lun / 'file').read_text().strip())
        return False

    def holds(self):
        """Le stockage des images doit rester ouvert en écriture. Sans verrou."""
        return self.opened == 'rw' or (self.on and not self.locked)

    def stamp(self):
        """Repère les écritures : le PC et le Pi modifient la date du fichier."""
        value = self.image.stat().st_mtime_ns
        if value != self.mark:
            if self.mark is not None:
                self.changed = time.monotonic()
            self.mark = value
        return value

    def writing_now(self, delay=QUIET):
        if not self.on:
            return False
        with contextlib.suppress(OSError, Refus):
            self.stamp()
        return time.monotonic() - self.changed < delay

    # ===== Ouverture côté Pi =====

    def open(self, mode):
        """Monte la clé ici, le temps d'une opération."""
        self.used = time.monotonic()
        if self.opened == mode or (self.opened == 'rw' and mode == 'ro'):
            return
        need(self.close(), 'Un téléchargement depuis la clé est en cours. Attends la fin.')
        need(self.weight(), "La clé n'existe pas encore")
        kind, start, length = volume(self.image)
        MOUNT.mkdir(exist_ok=True)
        if mode == 'rw':
            with self.iso.writing():  # Rend le stockage inscriptible ; holds() l'y maintient
                self.opened = 'rw'
        flags = ['-r'] if mode == 'ro' else []
        made = run('losetup', '--find', '--show', *flags, '-o', str(start), '--sizelimit', str(length), str(self.image))
        self.loop = made.stdout.strip()
        options = f'{mode},nodev,nosuid,noexec,umask=022' + (f',utf8=1,shortname=mixed,time_offset={time.localtime().tm_gmtoff // 60}' if kind == 'vfat' else '')
        done = made.returncode == 0 and run('mount', '-t', kind, '-o', options, self.loop, str(MOUNT), timeout=60)
        if not done or done.returncode:
            print('Clé:', (made.stderr + (done.stderr if done else '')).strip(), flush=True)
            self.close()
            raise Refus('La clé ne peut pas être lue. Vérifie-la depuis le PC, ou efface-la.')
        self.opened = mode
        self.used = time.monotonic()

    def close(self):
        """Démonte la clé. Faux si quelqu'un la lit encore."""
        if str(MOUNT) in mounts() and run('umount', str(MOUNT), timeout=120).returncode:
            return False
        if self.loop:
            run('losetup', '-d', self.loop)
            self.loop = ''
        if self.opened == 'rw':
            self.iso.last_write = time.monotonic()  # Il repassera seul en lecture seule
        self.opened = ''
        return True

    def leave(self):
        """Libère le stockage des images, avant qu'il ne change de mains."""
        need(not self.on, "La clé USB virtuelle est branchée au PC. Débranche-la d'abord.")
        need(self.job['state'] != 'run' and not self.uploading(), 'La clé USB virtuelle est en cours d\'utilisation')
        with self.lock:
            need(self.close(), 'Un téléchargement depuis la clé USB virtuelle est en cours')

    def free(self):
        need(not self.on, "La clé est branchée au PC. Débranche-la d'abord.")
        need(self.job['state'] != 'run', 'Une opération sur la clé est en cours')

    @contextlib.contextmanager
    def writing(self):
        with self.lock:
            self.free()
            self.open('rw')
            self.writers += 1
        try:
            yield MOUNT
        finally:
            with self.lock:
                self.writers -= 1
                self.used = self.last_write = time.monotonic()
                self.cache = None

    def view(self):
        """Contenu de la clé, relu seulement quand il a changé."""
        with self.lock:
            if self.opened == 'rw':
                mark = None
            else:
                mark = self.stamp()
                if self.cache and (self.cache['mark'] == mark or self.writing_now()):
                    return self.cache
                if self.opened and not self.close():
                    return self.cache or {}  # Un téléchargement lit encore l'ancienne version
                self.open('ro')
            stat = os.statvfs(MOUNT)
            self.cache = {'mark': mark, 'files': self.listing(), 'partials': self.partials(), 'size': stat.f_blocks * stat.f_frsize,
                          'free': stat.f_bavail * stat.f_frsize, 'fs': volume(self.image)[0]}
            return self.cache

    def state(self):
        result = {'problem': '', 'job': self.job_state(), 'exists': False, 'ready': self.drive(), 'attached': self.on, 'busy': self.writing_now(),
                  'readonly': self.locked, 'pc': self.iso.pc(), 'image': self.iso.mode()[0] == 'image', 'files': [], 'partials': [], 'size': 0, 'free': 0, 'fs': '', 'room': 0}
        try:
            need(self.iso.mode()[0] != 'disk', 'Tout le stockage est prêté au PC en ce moment. Termine ce mode dans le menu ISO.')
            need(self.iso.mounted(), "Le stockage des images n'est pas disponible")
            stat = os.statvfs(self.iso.base())
            result['room'] = max(0, stat.f_bavail * stat.f_frsize - self.iso.MARGIN)
            result['exists'] = bool(self.weight())
            result['total'] = self.weight()
            if result['exists'] and self.job['state'] != 'run':
                result.update({k: v for k, v in self.view().items() if k != 'mark'})
        except Refus as error:
            result['problem'] = str(error)
        except OSError as error:
            print('Clé:', type(error).__name__, error, flush=True)
            result['problem'] = 'La clé ne répond pas. Nouvel essai dans un instant.'
        return result

    def begin(self, data):
        with self.lock:
            self.free()
            self.open('rw')
            self.LARGEST = (1 << 32) - 1 if volume(self.image)[0] == 'vfat' else 1 << 60  # pylint: disable=invalid-name
        return super().begin(data)

    def download(self, name):
        with self.lock:
            need(self.job['state'] != 'run' and not self.writing_now(), 'Le PC écrit sur la clé. Réessaie dans un instant.')
            self.view()
            self.open('ro')
            path = self.resolve(name)
            need(path.is_file(), 'Seuls les fichiers peuvent être téléchargés')
            return self.relative(path), path.name

    # ===== Branchement au PC =====

    def attach(self, data):
        if data.get('on'):
            self.plug()
        else:
            self.unplug(bool(data.get('force')))
        return self.state()

    def set(self, name, value):
        (self.lun / name).write_text(value + '\n')

    def plug(self):
        with self.lock:
            self.free()
            need(self.iso.mode()[0] != 'disk', 'Tout le stockage est déjà prêté au PC')
            need(self.weight(), "La clé n'existe pas encore")
            need(self.drive(), "Le second lecteur USB n'est pas activé")
            need(not self.uploading(), 'Un envoi est en cours. Attends la fin.')
            if self.opened == 'rw' or self.view().get('partials'):
                self.open('rw')
                shutil.rmtree(MOUNT / PARTIAL, ignore_errors=True)  # Le PC n'a pas à voir les envois interrompus
                self.cache = None
            for _ in range(5):
                if self.close():
                    break
                time.sleep(1)
            else:
                raise Refus('Un téléchargement depuis la clé est en cours. Attends la fin.')
            os.sync()
            self.locked = bool(self.settings().get('readonly'))
            try:
                with contextlib.nullcontext() if self.locked else self.iso.writing():
                    self.set('cdrom', '0')
                    self.set('ro', '1' if self.locked else '0')
                    self.stamp()
                    self.changed = -60.0
                    self.on = True  # Avant l'ouverture : le stockage ne doit plus repasser en lecture seule
                    self.set('file', str(self.image))
                need(self.attached(), '')
                self.nudge.set()
            except (OSError, Refus) as error:
                self.on = False
                raise Refus(str(error) or "La prise USB n'a pas accepté la clé. Rien n'a été changé.") from error

    def unplug(self, force=False):
        with self.lock:
            if not self.on:
                return
            need(force or not self.writing_now(3), 'Le PC écrit encore sur la clé. Attends quelques secondes.')
            if self.attached():
                try:
                    self.set('forced_eject' if force else 'file', '')
                except OSError as error:
                    raise Refus("Le PC garde la clé verrouillée. Éjecte-la d'abord depuis le PC.") from error
                for _ in range(20):
                    if not self.attached():
                        break
                    time.sleep(0.1)
                need(not self.attached(), "La prise USB n'a pas rendu la clé")
            self.returned()

    def returned(self):
        self.on = False
        self.cache = None
        os.sync()
        self.iso.last_write = time.monotonic()

    # ===== Création =====

    def create(self, data):
        size, kind = data.get('size'), data.get('fs', 'vfat')
        need(size in SIZES and kind in ('vfat', 'exfat'), 'Taille ou format inconnu')
        self.free()
        need(not self.uploading(), 'Un envoi est en cours. Attends la fin.')
        need(not self.weight() or data.get('confirm') == 'EFFACER', 'La clé existe déjà')
        need(self.drive() or self.iso.mode()[0] == 'none', "Éjecte d'abord l'image branchée au PC : la prise USB va être reconfigurée.")
        self.iso.ready()
        stat = os.statvfs(self.iso.base())
        need(size + self.iso.MARGIN < stat.f_bavail * stat.f_frsize + self.weight(), 'Pas assez de place sur le Pi pour cette taille')
        with self.lock:
            need(self.close(), 'Un téléchargement depuis la clé est en cours. Attends la fin.')
        return self.start('cle', 'Création de la clé', lambda: self.build(size, kind))

    def build(self, size, kind):
        self.enable()
        self.step('Création de la clé')
        with self.iso.writing() as base:
            folder = base / STORE
            folder.mkdir(exist_ok=True)
            self.image.unlink(missing_ok=True)
            self.cache = self.mark = None
            draft = folder / 'nouvelle.img'
            draft.unlink(missing_ok=True)
            try:
                self.reserve(draft, size)
                self.step('Formatage')
                self.format(draft, size, kind)
                os.rename(draft, self.image)
            finally:
                draft.unlink(missing_ok=True)
            os.sync()
        with self.lock:
            self.open('rw')
            probe = MOUNT / 'essai.txt'
            probe.write_text('ok')
            need(probe.read_text() == 'ok', "La nouvelle clé ne s'écrit pas correctement")
            probe.unlink()
        return 'La clé est prête', {}

    def reserve(self, path, size):
        """Occupe toute la place d'avance : le PC ne tombera jamais sur un disque plein."""
        if run('fallocate', '-l', str(size), str(path), timeout=300).returncode == 0:
            return
        block = bytes(4 << 20)  # exFAT ne sait pas réserver : on écrit des zéros
        self.job['total'] = size
        with open(path, 'wb', buffering=0) as file:
            while self.job['done'] < size:
                need(not self.cancelled.is_set(), 'Création annulée')
                file.write(block)
                self.job['done'] += len(block)
                if self.job['done'] % (32 << 20) == 0:
                    os.fsync(file.fileno())
                    os.posix_fadvise(file.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)
            os.fsync(file.fileno())

    @staticmethod
    def format(path, size, kind):
        entry = bytes((0, 0xfe, 0xff, 0xff, 0x0c if kind == 'vfat' else 0x07, 0xfe, 0xff, 0xff))
        entry += (START // 512).to_bytes(4, 'little') + ((size - START) // 512).to_bytes(4, 'little')
        with open(path, 'r+b') as file:
            file.write(bytes(440) + os.urandom(4) + bytes(2) + entry + bytes(48) + b'\x55\xaa')
        if kind == 'vfat':
            result = run('mkfs.vfat', '-F', '32', '-n', 'PIKVM', '-h', str(START // 512), f'--offset={START // 512}', str(path), str((size - START) // 1024), timeout=300)
            need(result.returncode == 0, "Le formatage de la clé a échoué")
            return
        loop = run('losetup', '--find', '--show', '-o', str(START), str(path)).stdout.strip()
        need(loop, "Le formatage de la clé a échoué")
        try:
            exfat.make(loop, 'PIKVM')
        finally:
            run('losetup', '-d', loop)

    def enable(self):
        """Active une fois pour toutes le second lecteur USB de PiKVM."""
        if self.drive():
            return
        need(self.iso.mode()[0] == 'none', "Éjecte d'abord l'image branchée au PC")
        self.step('Activation du second lecteur USB, le KVM se coupe quelques secondes')
        valid = False
        with writable():
            for text in (CONFIG + NAMED, CONFIG):  # Le nom du lecteur manque aux anciennes versions
                write(OVERRIDE, text)
                with contextlib.suppress(OSError, subprocess.SubprocessError):
                    valid = run('kvmd', '--dump-config', timeout=90).returncode == 0
                if valid:
                    break
            else:
                OVERRIDE.unlink()
        need(valid, "Cette version de PiKVM refuse un second lecteur USB. Rien n'a été changé.")
        self.rebuild()
        if not self.drive() or not images.LUN.is_dir():
            with writable():
                OVERRIDE.unlink(missing_ok=True)
            self.rebuild()
            raise Refus("Le second lecteur USB n'a pas démarré. La prise USB est revenue à son état d'avant.")

    def rebuild(self):
        """Refait la prise USB sans redémarrer le Pi."""
        run('systemctl', 'stop', 'kvmd.service', timeout=60)
        try:
            run('systemctl', 'restart', 'kvmd-otg.service', timeout=60)
        finally:
            run('systemctl', 'start', 'kvmd.service', timeout=60)
        for _ in range(30):
            if self.iso.kvmd('GET', '/msd') is not None:
                break
            time.sleep(1)

    def erase(self, data):
        need(data.get('confirm') == 'EFFACER', 'Confirmation manquante')
        self.free()
        need(not self.uploading(), 'Un envoi est en cours. Attends la fin.')
        with self.lock:
            need(self.close(), 'Un téléchargement depuis la clé est en cours. Attends la fin.')
            with self.iso.writing() as base:
                shutil.rmtree(base / STORE, ignore_errors=True)
            self.cache = self.mark = None
        return self.state()

    # ===== Surveillance =====

    def recover(self):
        """Service relancé : retrouve la clé là où elle en était."""
        if str(MOUNT) in mounts():
            run('umount', str(MOUNT), timeout=60)
        for line in run('losetup', '-n', '-O', 'NAME,BACK-FILE').stdout.splitlines():
            if line.endswith('/' + STORE + '/cle.img'):
                run('losetup', '-d', line.split()[0])
        self.on = self.attached()
        if self.on:
            with contextlib.suppress(OSError):
                self.locked = (self.lun / 'ro').read_text().strip() == '1'

    def watch(self):
        self.recover()
        while True:
            try:
                if not BOOTED.exists() and self.iso.mounted() and self.iso.kvmd('GET', '/msd') is not None:
                    BOOTED.touch()
                    if self.settings().get('auto') and self.weight() and self.drive() and not self.on:
                        self.plug()
                if self.on:
                    self.writing_now()
                    if not self.attached():  # Éjectée depuis le PC
                        with self.lock:
                            self.returned()
                if self.opened and not self.writers and time.monotonic() - self.used > 5 and self.lock.acquire(timeout=1):
                    try:
                        self.close()
                    finally:
                        self.lock.release()
            except Refus as error:
                print('Clé:', error, flush=True)
            except Exception as error:  # pylint: disable=broad-except
                print('Clé:', type(error).__name__, error, flush=True)
            self.nudge.wait(2 if self.on or self.opened or not BOOTED.exists() else 6)
            self.nudge.clear()
