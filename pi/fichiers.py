"""Gestion de fichiers commune aux images et à la clé USB virtuelle.

Liste, rangement, envois par morceaux et tâches longues. Les classes filles
disent où sont les fichiers et quand on peut y écrire.
"""
import contextlib
import hashlib
import json
import os
import re
import shutil
import threading
import time
import unicodedata
from pathlib import Path

from commun import Refus, need, write

PARTIAL = '.envois'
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


def good_name(name):
    name = unicodedata.normalize('NFC', str(name)).strip()
    need(name and not name.startswith('.') and not name.endswith('.') and len(name.encode('utf-16-le')) <= 400
         and len(name.encode()) <= 240 and name.isprintable() and not re.search(r'[<>:"/\\|?*]', name)
         and name != 'lost+found' and not re.fullmatch(r'(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?', name),
         'Nom invalide : évite < > : " / \\ | ? * et le point au début ou à la fin')
    return name


class Fichiers:
    MARGIN = 64 << 20         # Place toujours laissée libre
    LARGEST = 1 << 60
    SMALLEST = 1
    STOPPABLE = ('hash', 'url')  # Tâches qu'on peut annuler

    def __init__(self, settings):
        self.settings = settings
        self.lock = threading.RLock()
        self.chunks = {}       # Un verrou par envoi en cours
        self.active = {}       # Dernière activité de chaque envoi
        self.writers = 0
        self.last_write = 0.0
        self.job = {'state': 'idle'}
        self.cancelled = threading.Event()

    def base(self):
        raise NotImplementedError

    def writing(self):
        raise NotImplementedError

    def state(self):
        raise NotImplementedError

    def unused(self, path):
        """Refuse de toucher à un élément en service."""

    def own(self, path):
        """Donne le fichier au bon propriétaire si le format en a un."""

    def routes(self):
        return {'/mkdir': self.mkdir, '/rename': self.rename, '/move': self.move, '/delete': self.delete,
                '/begin': self.begin, '/finish': self.finish, '/drop': self.drop, '/cancel': self.cancel}

    def job_state(self):
        job = dict(self.job)
        if job['state'] in ('done', 'error') and time.monotonic() - job['ended'] > 600:
            job = {'state': 'idle'}
        job.pop('ended', None)
        return job

    def uploading(self):
        return bool(self.writers) or any(time.monotonic() - t < 30 for t in self.active.values())

    # ===== Chemins et liste =====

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
        need(isinstance(size, int) and size >= self.SMALLEST, 'Fichier vide')
        need(size <= self.LARGEST, 'Trop gros : ce format est limité à 4 Go par fichier')
        folder, name = self.target(data)
        key = hashlib.sha256(json.dumps([folder, name, size, data.get('stamp')]).encode()).hexdigest()[:20]
        with self.lock, self.writing() as base:
            store = base / PARTIAL
            store.mkdir(exist_ok=True)
            part = store / f'{key}.part'
            offset = part.stat().st_size if part.exists() else 0
            stat = os.statvfs(base)
            need(size - offset + self.MARGIN < stat.f_bavail * stat.f_frsize, f'Pas assez de place pour « {name} »')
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
            print(type(self).__name__, kind, type(error).__name__, error, flush=True)
            text = str(error) if isinstance(error, Refus) else "L'opération a échoué"
            self.job = {'state': 'error', 'kind': kind, 'message': text, 'ended': time.monotonic()}

    def step(self, text):
        self.job['text'] = text

    def cancel(self, _data):
        if self.job['state'] == 'run':
            need(self.job['kind'] in self.STOPPABLE, 'Cette opération ne peut pas être interrompue')
            self.cancelled.set()
        else:
            self.job = {'state': 'idle'}
        return self.state()
