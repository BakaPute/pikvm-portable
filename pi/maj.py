"""Mise à jour depuis GitHub, lancée de la page web ou de l'écran.

L'installation tourne dans un service à part : elle remplace celui-ci. Au
redémarrage, le nouveau service lit le résultat, puis met l'écran à jour.
"""
import json
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path

from commun import RUN, Refus, need, run, write

REPO = 'BakaPute/pikvm-portable'
BRANCH = 'main'
VERSION = Path(__file__).with_name('version.json')
FOLDER = RUN / 'maj'
USEFUL = ('pi/', 'rp2040/', 'install.sh')  # Le reste du dépôt ne change rien sur l'appareil
LONGEST = 900
SCRIPT = 'PORTABLE_NO_REBOOT=1 PORTABLE_REF="$2" bash "$1/install.sh" > "$1/journal" 2>&1; echo $? > "$1/fin.tmp"; mv "$1/fin.tmp" "$1/fin"'


def fetch(url, missing=False):
    try:
        done = run('curl', '-sSL', '--proto', '=https', '--max-time', '20', '-A', 'pikvm-portable', '-w', '\n%{http_code}', url, timeout=30)
    except subprocess.TimeoutExpired as error:
        raise Refus('GitHub ne répond pas') from error
    body, _, code = done.stdout.rpartition('\n')
    if missing and code == '404':
        return None
    need(code not in ('403', '429'), 'GitHub limite les demandes. Réessaie dans une heure.')
    need(done.returncode == 0 and code == '200', 'GitHub ne répond pas. Vérifie que le Pi a accès à Internet.')
    return body


def day(text):
    return int(datetime.fromisoformat(text.replace('Z', '+00:00')).timestamp())


class Maj:
    def __init__(self, busy, ecran):
        self.busy = busy          # Lève un refus si l'appareil est occupé
        self.ecran = ecran
        self.lock = threading.Lock()
        self.latest = None
        self.checked = 0.0
        self.job = {'state': 'idle'}

    @staticmethod
    def installed():
        try:
            data = json.loads(VERSION.read_text())
            return {'commit': str(data.get('commit', '')), 'date': int(data.get('date') or 0)}
        except (OSError, ValueError):
            return {'commit': '', 'date': 0}

    def state(self):
        return {'installed': self.installed(), 'latest': self.latest, 'job': self.job}

    def check(self, data=None):
        """Compare avec la version publiée. Le résultat sert 10 minutes, sauf demande contraire."""
        with self.lock:
            if self.job['state'] != 'run' and (data or {}).get('force'):
                self.job = {'state': 'idle'}
            if self.job['state'] != 'run' and (not self.latest or (data or {}).get('force') or time.monotonic() - self.checked > 600):
                self.latest = self.compare()
                self.checked = time.monotonic()
        return self.state()

    def compare(self):
        api = f'https://api.github.com/repos/{REPO}/'
        try:
            head = json.loads(fetch(f'{api}commits/{BRANCH}'))
            latest = {'commit': head['sha'], 'date': day(head['commit']['committer']['date']), 'news': [], 'available': True, 'trial': False}
            mine = self.installed()['commit']
            answer = fetch(f'{api}compare/{mine}...{head["sha"]}', missing=True) if mine else None
            if answer:
                data = json.loads(answer)
                titles = [c['commit']['message'].split('\n')[0] for c in data['commits']]
                latest.update(available=any(f['filename'].startswith(USEFUL) for f in data['files']),
                              trial=data['status'] in ('behind', 'diverged'),
                              news=[t for t in titles if not t.startswith('Merge ')][-8:])
            return latest
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise Refus('Réponse de GitHub illisible') from error

    # ===== Installation =====

    def start(self, _data=None):
        with self.lock:
            need(self.job['state'] != 'run', 'Une mise à jour est déjà en cours')
            need(self.latest and self.latest['available'], 'Aucune mise à jour à installer')
            self.busy()
            target = self.latest['commit']
            script = fetch(f'https://raw.githubusercontent.com/{REPO}/{target}/install.sh')
            need(script.startswith('#!/bin/bash') and 'main "$@"' in script, 'Fichier reçu incomplet, réessaie')
            FOLDER.mkdir(mode=0o700, exist_ok=True)
            for name in ('fin', 'journal'):
                (FOLDER / name).unlink(missing_ok=True)
            write(FOLDER / 'install.sh', script)
            write(FOLDER / 'etat.json', json.dumps({'commit': target}))
            begun = run('systemd-run', '--quiet', '--collect', '--unit=portable-maj', '/bin/bash', '-c', SCRIPT, 'maj', str(FOLDER), target)
            if begun.returncode:
                print('Mise à jour:', begun.stderr.strip(), flush=True)
                (FOLDER / 'etat.json').unlink()
                raise Refus("La mise à jour n'a pas pu démarrer")
            self.job = {'state': 'run', 'text': 'Téléchargement et installation'}
        threading.Thread(target=self.follow, daemon=True).start()
        return self.state()

    def recover(self):
        """Au démarrage du service : reprend le suivi là où l'ancien s'est arrêté."""
        if (FOLDER / 'etat.json').exists():
            self.job = {'state': 'run', 'text': 'Installation'}
            threading.Thread(target=self.follow, daemon=True).start()

    def follow(self):
        try:
            message = self.finish()
            self.job = {'state': 'done', 'message': message}
        except Exception as error:  # pylint: disable=broad-except
            print('Mise à jour:', type(error).__name__, error, flush=True)
            self.job = {'state': 'error', 'message': str(error) if isinstance(error, Refus) else 'La mise à jour a échoué'}
        (FOLDER / 'etat.json').unlink(missing_ok=True)
        self.latest = None
        self.ecran.busy()
        self.ecran.toast(self.job['message'], self.job['state'] == 'error')

    def finish(self):
        end = time.monotonic() + LONGEST
        while not (FOLDER / 'fin').exists():
            need(time.monotonic() < end, "La mise à jour ne répond plus. Redémarre le Pi, puis réessaie.")
            self.ecran.busy('Mise à jour du Pi, ne coupe pas')
            time.sleep(1)
        journal = (FOLDER / 'journal').read_text(errors='replace')
        if (FOLDER / 'fin').read_text().strip() != '0':
            print(journal[-2000:], flush=True)
            reasons = [line.partition('ERREUR : ')[2] for line in journal.splitlines() if 'ERREUR : ' in line]
            raise Refus('Mise à jour annulée, rien n\'a changé' + (f' : {reasons[0]}' if reasons else ''))
        text = 'Mise à jour terminée' + ('. Redémarre le Pi pour finir.' if 'Redémarre le Pi' in journal else '')
        return text + self.screen()

    def screen(self):
        """Met aussi l'écran à jour, avec ses propres sécurités."""
        ecran, end = self.ecran, time.monotonic() + 40
        while not ecran.link.linked and time.monotonic() < end:
            time.sleep(0.5)
        time.sleep(1)
        if not ecran.link.linked or ecran.legacy or ecran.version == ecran.firmware_version():
            return ''
        self.job = {'state': 'run', 'text': "Mise à jour de l'écran"}
        ecran.busy()
        try:
            ecran.update()
            while ecran.update_job['state'] == 'run':
                time.sleep(0.5)
            need(ecran.update_job['state'] == 'done', '')
        except Refus:
            return ". L'écran a gardé son ancienne version : réessaie dans Réglages > Écran."
        return ''
