"""Suivi de la batterie, joué en accéléré avec une horloge simulée."""
import sys
import tempfile
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pi'))
import suivi  # noqa: E402  pylint: disable=wrong-import-position

FOLDER = Path(tempfile.mkdtemp())
suivi.SAVED, suivi.LIVE, suivi.ECO = FOLDER / 'carte.json', FOLDER / 'memoire.json', FOLDER / 'eco.json'
suivi.SYNCED, suivi.CPUFREQ = FOLDER / 'heure', FOLDER / 'cpu'
suivi.writable = __import__('contextlib').nullcontext
(suivi.CPUFREQ / 'policy0').mkdir(parents=True)
(suivi.CPUFREQ / 'policy0/cpuinfo_max_freq').write_text('1000000')


def check(name, okay, seen=''):
    print('ok  ' if okay else 'ÉCHEC', name, '' if okay else seen)
    if not okay:
        sys.exit(1)


class Clock:
    mono, wall = 100.0, 1_780_000_000.0
    monotonic = staticmethod(lambda: Clock.mono)
    time = staticmethod(lambda: Clock.wall)


suivi.time = Clock


class Screen:
    eco = stopping = False

    def __init__(self):
        self.battery, self.speed, self.said, self.video, self.fps = {'percent': 90.0, 'volts': 4.1}, -20.0, [], None, 30
        self.link = types.SimpleNamespace(linked=True)
        self.iso = types.SimpleNamespace(kvmd=self.kvmd)

    def kvmd(self, method, _path, **params):
        if method == 'POST':
            self.fps = params['desired_fps']
        return {'streamer': self.video, 'params': {'desired_fps': self.fps}}

    def rate(self):
        return self.speed

    def toast(self, text, bad=False):
        self.said.append((text, bad))

    def send_config(self):
        pass


VALUES, WIFI = {'capacity': 3000, 'alert': 20, 'eco_at': 15, 'done': True}, [False]


def make():
    return suivi.Suivi(Screen(), lambda: VALUES, lambda: WIFI[0], lambda v: WIFI.__setitem__(0, v))


def play(follow, minutes, speed):
    follow.ecran.speed = speed
    for _ in range(minutes):
        Clock.mono += 60
        Clock.wall += 60
        follow.ecran.battery['percent'] = max(0.0, min(100.0, follow.ecran.battery['percent'] + speed / 60))
        follow.measure()
        follow.alert()
        follow.decide()


one = make()
play(one, 60, -20)
check('autonomie restante', abs(one.left() - 210) < 6, one.left())
check('consommation estimée', abs(one.watts(one.rate()) - 2.22) < .05, one.watts(one.rate()))
check('autonomie mesurée', abs(one.endurance()[0] - 300) < 8, one.endurance())
one.ecran.video = {}
play(one, 60, -30)
rows = {r['name']: r['rate'] for r in one.usages()}
check('selon l\'usage', abs(rows['Au repos'] - 20) < 1 and abs(rows['KVM ouvert'] - 30) < 1, rows)
# L'heure est corrigée de deux jours par le réseau
before = len(one.data['points'])
Clock.wall += 172800
suivi.SYNCED.touch()
play(one, 2, -30)
times = [p[0] for p in one.data['points']]
check('heure corrigée sans trou', len(times) == before + 2 and max(b - a for a, b in zip(times, times[1:])) < 130 and abs(times[-1] - Clock.wall) < 2)
check('pas encore d\'alerte', not one.ecran.said)
play(one, 42, -30)
check('alerte une seule fois', sum(bad for _, bad in one.ecran.said) == 1 and one.warned, one.ecran.said)
play(one, 12, -30)
check('économie automatique', one.eco and one.ecran.fps == 15 and WIFI[0] and (suivi.CPUFREQ / 'policy0/scaling_max_freq').read_text() == '800000')
# Service relancé : même démarrage, rien n'est perdu
two = make()
two.ecran.battery, two.ecran.fps = one.ecran.battery, 15
check('reprise après relance', two.eco and len(two.data['points']) == len(one.data['points']) and two.data['run'])
play(two, 5, 40)
check('en charge : économie arrêtée', not two.eco and two.ecran.fps == 30 and not WIFI[0] and (suivi.CPUFREQ / 'policy0/scaling_max_freq').read_text() == '1000000')
check('utilisation enregistrée', len(two.data['runs']) == 1 and two.data['runs'][0]['video'] > 100, two.data['runs'])
play(two, 140, 40)
two.ecran.battery['percent'] = 100.0
play(two, 5, 0.2)
check('chargée, annoncé une fois', [t for t, _ in two.ecran.said].count('Batterie chargée') == 1, two.ecran.said)
two.choose({'mode': 'on'})
check('économie à la main', two.eco)
two.choose({'mode': 'auto'})
check('retour en automatique', not two.eco)
# Redémarrage sans réseau, avec une horloge en retard
two.last_words()
suivi.LIVE.unlink()
suivi.SYNCED.unlink()
last = two.data['points'][-1][0]
Clock.mono, Clock.wall = 30.0, 1_700_000_000.0
three = make()
three.ecran.battery['percent'] = 80.0
play(three, 10, -20)
times = [p[0] for p in three.data['points']]
check('horloge en retard : ordre gardé', times == sorted(times) and times[-1] > last)
play(three, 60 * 24 * 9, 0)
check('historique borné', len(three.data['points']) < 2600 and suivi.LIVE.stat().st_size < 120000, (len(three.data['points']), suivi.LIVE.stat().st_size))
three.clear()
check('effacement', not three.data['points'] and not three.data['runs'])
