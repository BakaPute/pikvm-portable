"""Suivi de la batterie : courbe, autonomie mesurée, alertes et mode économie.

La jauge donne la charge et la tension, pas le courant. La consommation est donc
calculée : vitesse de décharge x capacité indiquée dans les réglages.

Une mesure par minute reste en mémoire (/run). La carte SD n'est écrite que
toutes les demi-heures et avant l'arrêt.
"""
import contextlib
import json
import threading
import time
from pathlib import Path

from commun import RUN, Refus, need, writable, write

SAVED = Path('/etc/kvmd/portable-batterie.json')
LIVE = RUN / 'batterie.json'
ECO = RUN / 'economie.json'
SYNCED = Path('/run/systemd/timesync/synchronized')
CPUFREQ = Path('/sys/devices/system/cpu/cpufreq')
STEP = 60            # Une mesure par minute
KEEP = 7 * 86400
FINE = 86400         # Au-delà d'un jour, une mesure sur dix suffit
GAP = 300            # Un trou plus long : l'appareil était éteint
WRITE = 1800
ECO_FPS, ECO_FREQ = 15, 800000
# Une mesure : [heure, charge %, tension, état, usage]
CHARGE, VIDEO, SAVING = 1, 1, 2
EMPTY = {'points': [], 'runs': [], 'run': None, 'boot': 0, 'offset': 0.0}


def duration(minutes):
    minutes = int(minutes)
    return f'{minutes // 60} h {minutes % 60:02d}' if minutes >= 60 else f'{minutes} min'


def slope(points):
    """Pourcents par heure sur ces mesures (droite des moindres carrés)."""
    if len(points) < 5 or points[-1][0] - points[0][0] < 240:
        return None
    n = len(points)
    x = sum(p[0] for p in points) / n
    y = sum(p[1] for p in points) / n
    spread = sum((p[0] - x) ** 2 for p in points)
    return 3600 * sum((p[0] - x) * (p[1] - y) for p in points) / spread if spread else None


class Suivi:
    def __init__(self, ecran, settings, power_save, set_power_save):
        self.ecran, self.settings = ecran, settings
        self.power_save, self.set_power_save = power_save, set_power_save
        self.lock = threading.RLock()
        self.data = dict(EMPTY)
        self.written = time.monotonic()
        self.dirty = False
        self.charging = None     # None tant qu'on ne sait pas
        self.wanted = None       # Mode économie choisi à la main, ou automatique
        self.warned = self.full = False
        self.eco = ECO.exists()
        self.load()

    # ===== Mémoire =====

    def load(self):
        for path in (LIVE, SAVED):
            try:
                data = json.loads(path.read_text())
                if isinstance(data.get('points'), list) and isinstance(data.get('runs'), list):
                    self.data = {**EMPTY, **data}
                    if path == SAVED:  # Nouveau démarrage du Pi
                        self.close_run()
                        self.data.update(boot=0, offset=0.0)
                    return
            except (OSError, ValueError, AttributeError):
                continue
        self.data = json.loads(json.dumps(EMPTY))

    def clock(self):
        """Heure de la mesure. Le Pi n'a pas d'horloge : elle est fausse tant que le réseau ne l'a pas donnée."""
        mono, data = time.monotonic(), self.data
        real = time.time() - mono
        if not data['boot']:
            last = data['points'][-1][0] if data['points'] else 0
            data['offset'] = real if SYNCED.exists() else max(real, last + STEP - mono)
            data['boot'] = int(mono + data['offset'])
        elif SYNCED.exists() and abs(real - data['offset']) > 30:
            # L'heure vient d'être corrigée : les mesures de ce démarrage aussi.
            shift = int(real - data['offset'])
            for point in data['points']:
                if point[0] >= data['boot']:
                    point[0] += shift
            if data['run'] and data['run']['start'] >= data['boot']:
                data['run']['start'] += shift
                data['run']['last'] += shift
            data['offset'] = real
            data['boot'] += shift
            now = mono + real
            data['points'] = sorted(p for p in data['points'] if p[0] <= now)
        return int(mono + data['offset'])

    def thin(self, now):
        points, last = [], 0
        for point in self.data['points']:
            age = now - point[0]
            if age < FINE or (age < KEEP and point[0] - last >= 600):
                points.append(point)
                last = point[0]
        self.data['points'] = points

    def save(self, card=False):
        """Copie en mémoire, et sur la carte si demandé."""
        with self.lock:
            text = json.dumps(self.data, separators=(',', ':'))
            write(LIVE, text, 0o600)
            if card and self.dirty:
                with writable():
                    write(SAVED, text, 0o600)
                self.dirty = False
                self.written = time.monotonic()

    def last_words(self):
        """Juste avant l'arrêt."""
        try:
            self.save(True)
        except (Refus, OSError) as error:
            print('Batterie:', error, flush=True)

    # ===== Mesures =====

    def rate(self):
        """Vitesse lissée sur la dernière demi-heure, sinon celle de la jauge."""
        now, recent = None, []
        for point in reversed(self.data['points']):
            now = now or point[0]
            if now - point[0] > 1800 or (point[3] & CHARGE) != int(bool(self.charging)) or (recent and recent[-1][0] - point[0] > GAP):
                break
            recent.append(point)
        found = slope(recent[::-1]) if recent and self.data['boot'] and recent[0][0] >= self.data['boot'] else None
        if found is None or (found > 0) != bool(self.charging):
            return self.ecran.rate()
        return found

    def left(self):
        """Minutes avant la batterie vide, ou pleine en charge."""
        rate, battery = self.rate(), self.ecran.battery
        if not battery or rate is None or abs(rate) < 0.5:
            return None
        return 60 * ((100 - battery['percent']) / rate if rate > 0 else battery['percent'] / -rate)

    def watts(self, rate, volts=3.7):
        return round(-rate / 100 * self.settings().get('capacity', 3000) / 1000 * volts, 2) if rate and rate <= -0.5 else None

    def direction(self):
        rate, battery = self.ecran.rate(), self.ecran.battery
        if rate is not None and abs(rate) > 1:
            self.charging = rate > 0
        elif self.charging is None and battery['percent'] < 97 and rate is not None:
            self.charging = False
        return self.charging

    def close_run(self):
        run, self.data['run'] = self.data['run'], None
        if run and run['last'] - run['start'] >= 600 and run['from'] - run['to'] >= 2:
            self.data['runs'] = [*self.data['runs'], run][-60:]

    def measure(self):
        battery = self.ecran.battery
        if not battery:
            return
        now = self.clock()
        charging = bool(self.direction())
        video = (self.ecran.iso.kvmd('GET', '/streamer') or {}).get('streamer') is not None
        with self.lock:
            points = self.data['points']
            if points and now <= points[-1][0]:
                return
            percent, volts = round(battery['percent'], 1), round(battery['volts'], 3)
            points.append([now, percent, volts, int(charging), VIDEO * video + SAVING * self.eco])
            run = self.data['run']
            if run and (charging or now - run['last'] > GAP):
                self.close_run()
                run = None
            if not charging:
                if not run:
                    run = self.data['run'] = {'start': now, 'last': now, 'from': percent, 'to': percent, 'video': 0}
                run['video'] += (now - run['last']) // 60 if video else 0
                run.update(last=now, to=percent)
            self.dirty = True
            self.thin(now)
            self.save()
            low = battery['percent'] < 10
            if time.monotonic() - self.written > (WRITE // 3 if low else WRITE):
                self.save(True)

    # ===== Bilan =====

    def endurance(self):
        """Durée mesurée d'une charge complète : (minutes, minutes observées)."""
        spent = drop = 0
        runs = self.data['runs'] + ([self.data['run']] if self.data['run'] else [])
        for run in reversed(runs):
            lost = run['from'] - run['to']
            if lost >= 2:
                spent += (run['last'] - run['start']) / 60
                drop += lost
            if drop >= 300:
                break
        return (round(spent / drop * 100), round(spent)) if drop >= 15 else (None, round(spent))

    def usages(self):
        """Vitesse de décharge selon l'usage, sur la semaine."""
        total = {}
        points = self.data['points']
        for one, two in zip(points, points[1:]):
            span = two[0] - one[0]
            if span <= 660 and not one[3] and not two[3] and one[4] == two[4] and one[1] - two[1] > -0.5:
                row = total.setdefault(one[4], [0, 0.0])
                row[0] += span
                row[1] += one[1] - two[1]
        names = {0: 'Au repos', VIDEO: 'KVM ouvert', SAVING: 'Au repos, en économie', VIDEO + SAVING: 'KVM ouvert, en économie'}
        rows = []
        for kind, (span, drop) in sorted(total.items()):
            if span >= 1200 and drop > 1:
                rate = drop / span * 3600
                rows.append({'name': names[kind], 'rate': round(rate, 1), 'watts': self.watts(-rate), 'minutes': span // 60, 'full': round(6000 / rate)})
        return rows

    def brief(self):
        battery = self.ecran.battery
        left = self.left()
        return {'percent': round(battery['percent']) if battery else None, 'charging': bool(self.charging), 'left': round(left) if left else None,
                'eco': self.eco, 'low': self.warned, 'full': self.full}

    def state(self):
        with self.lock:
            battery, rate = self.ecran.battery, self.rate()
            full, seen = self.endurance()
            return {**self.brief(), 'volts': round(battery['volts'], 2) if battery else None, 'rate': round(rate, 1) if rate is not None else None,
                    'watts': self.watts(rate, battery['volts'] if battery else 3.7), 'endurance': full, 'observed': seen, 'linked': self.ecran.link.linked,
                    'wanted': self.wanted, 'eco_at': self.settings().get('eco_at', 15), 'usages': self.usages(), 'run': self.data['run'],
                    'runs': self.data['runs'][-20:][::-1], 'points': [p[:2] + [p[3]] for p in self.data['points']]}

    def export(self):
        with self.lock:
            run = self.data['run']
            return {'points': self.data['points'], 'runs': self.data['runs'] + ([run] if run and run['from'] - run['to'] >= 2 else [])}

    def merge(self, other):
        """Ajoute un ancien historique à celui-ci, sans rien effacer."""
        def number(value):
            return isinstance(value, (int, float)) and not isinstance(value, bool)
        points, runs, now = other['points'], other['runs'], time.time()
        need(all(isinstance(p, list) and len(p) == 5 and all(map(number, p)) for p in points)
             and all(set(r) == {'start', 'last', 'from', 'to', 'video'} and all(map(number, r.values())) for r in runs), 'Historique illisible, laissé de côté')
        with self.lock:
            mine = self.data
            first = mine['points'][0][0] if mine['points'] else now
            mine['points'] = [p for p in points if p[0] < first] + mine['points']
            starts = {r['start'] for r in mine['runs']} | ({mine['run']['start']} if mine['run'] else set())
            mine['runs'] = sorted([*mine['runs'], *(r for r in runs if r['start'] not in starts and r['start'] < now)], key=lambda r: r['start'])[-60:]
            self.dirty = True
            self.save(True)

    def clear(self, _data=None):
        with self.lock:
            self.data = json.loads(json.dumps(EMPTY))
            self.dirty = True
            self.save(True)
        return self.state()

    # ===== Alertes =====

    def alert(self):
        battery, values = self.ecran.battery, self.settings()
        percent, level = battery['percent'], values.get('alert', 20)
        if self.charging or percent > level + 3:
            self.warned = False
        elif level and percent <= level and not self.warned and self.charging is False:
            self.warned = True
            left = self.left()
            self.ecran.toast(f'Batterie {percent:.0f} %' + (f', reste {duration(left)}' if left else '') + '. Branche le chargeur.', True)
        if not self.charging or percent < 95:
            self.full = False
        elif not self.full and values.get('done', True) and (percent >= 99.5 or (percent >= 97 and abs(self.ecran.rate() or 0) < 1)):
            self.full = True
            self.ecran.toast('Batterie chargée')

    # ===== Mode économie =====

    def choose(self, data):
        mode = data.get('mode')
        need(mode in ('auto', 'on', 'off'), 'Choix inconnu')
        self.wanted = None if mode == 'auto' else mode == 'on'
        self.decide()
        return self.state()

    def decide(self):
        battery, level = self.ecran.battery, self.settings().get('eco_at', 15)
        with self.lock:
            if self.charging and self.wanted is False:
                self.wanted = None  # Un refus ne vaut que jusqu'à la prochaine charge
            if self.wanted is not None:
                want = self.wanted
            elif not battery or self.charging is None:
                want = self.eco
            else:
                want = not self.charging and bool(level) and battery['percent'] <= level + (3 if self.eco else 0)
            if want != self.eco:
                self.switch(want)

    def switch(self, on):
        """Ralentit le processeur et la vidéo, écran plus vite éteint, Wi-Fi en économie."""
        params = (self.ecran.iso.kvmd('GET', '/streamer') or {}).get('params') or {}
        if on:
            before = {'fps': params.get('desired_fps'), 'wifi': self.power_save()}
            write(ECO, json.dumps(before))
            self.frequency(ECO_FREQ)
            if (before['fps'] or 0) > ECO_FPS or before['fps'] == 0:
                self.ecran.iso.kvmd('POST', '/streamer/set_params', desired_fps=ECO_FPS)
            if before['wifi'] is False:
                with contextlib.suppress(Refus):
                    self.set_power_save(True)
        else:
            try:
                before = json.loads(ECO.read_text())
            except (OSError, ValueError):
                before = {}
            self.frequency(None)
            if before.get('fps') is not None and params.get('desired_fps') == ECO_FPS:
                self.ecran.iso.kvmd('POST', '/streamer/set_params', desired_fps=before['fps'])
            if before.get('wifi') is False:
                with contextlib.suppress(Refus):
                    self.set_power_save(False)
            ECO.unlink(missing_ok=True)
        self.eco = self.ecran.eco = on
        self.ecran.send_config()
        self.ecran.toast('Mode économie activé' if on else 'Mode économie arrêté')

    @staticmethod
    def frequency(limit):
        for policy in CPUFREQ.glob('policy*'):
            with contextlib.suppress(OSError):
                top = (policy / 'cpuinfo_max_freq').read_text().strip()
                (policy / 'scaling_max_freq').write_text(str(min(limit, int(top))) if limit else top)

    # ===== Boucle =====

    def watch(self):
        self.ecran.eco = self.eco
        due = 0.0
        while True:
            time.sleep(2)
            try:
                if self.ecran.stopping or not self.ecran.link.linked or not self.ecran.battery:
                    continue
                now = time.monotonic()
                if now >= due:
                    due = now + STEP
                    self.measure()
                self.alert()
                self.decide()
            except Exception as error:  # pylint: disable=broad-except
                print('Batterie:', type(error).__name__, error, flush=True)
