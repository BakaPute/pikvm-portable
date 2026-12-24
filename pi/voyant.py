"""Voyant RVB du RP2040 : couleur fixe, liée à une mesure, ou donnée par un script.

Le script de l'utilisateur tourne à part (« python voyant.py »), sans aucun droit
sur le système : il reçoit les mesures et ne renvoie qu'une couleur.
"""
import json
import os
import re
import select
import subprocess
import sys
import time

COLORS = {'rouge': 0xff0000, 'orange': 0xff5000, 'jaune': 0xffb000, 'vert': 0x00ff00, 'cyan': 0x00ffc0, 'bleu': 0x0000ff,
          'violet': 0x8000ff, 'rose': 0xff0060, 'blanc': 0xffb090, 'noir': 0, 'eteint': 0, 'éteint': 0}
EFFECTS = {'fixe': 0, 'respire': 1, 'clignote': 2, 'arc': 3}
MODES = {'etat': 'État du Pi', 'fixe': 'Couleur choisie', 'batterie': 'Batterie', 'cpu': 'Charge CPU', 'temp': 'Température',
         'wifi': 'Signal Wi-Fi', 'usb': 'Image ou clé USB', 'script': 'Mon script'}
EXAMPLE = '''# led(e) est appelée deux fois par seconde et renvoie une couleur.
# e contient : batterie, volts, charge, cpu, ram, temp, wifi, usb,
#              heure, minute, seconde, compteur
# Une mesure indisponible vaut None.
# Couleur : 'rouge', '#ff8800', (255, 136, 0), ou avec un effet :
#           ('bleu', 'respire')   effets : fixe, respire, clignote, arc

def led(e):
    if e['batterie'] is not None and e['batterie'] < 20:
        return 'rouge', 'clignote'
    if e['usb']:
        return 'bleu', 'respire'
    if e['cpu'] > 80:
        return 'orange'
    return 'vert'
'''


def rgb(value):
    """Nom, '#rrggbb' ou (r, v, b) -> trois valeurs de 0 à 255."""
    if isinstance(value, str):
        text = value.strip().lower()
        number = COLORS.get(text)
        if number is None:
            if not re.fullmatch(r'#[0-9a-f]{6}', text):
                raise ValueError(f'couleur inconnue : {value[:20]}')
            number = int(text[1:], 16)
        return number >> 16, number >> 8 & 255, number & 255
    if isinstance(value, (tuple, list)) and len(value) == 3 and all(isinstance(v, (int, float)) for v in value):
        return tuple(max(0, min(255, int(v))) for v in value)
    raise ValueError("led(e) doit renvoyer une couleur, par exemple 'vert' ou '#ff8800'")


def result(value):
    """Réponse du script -> (r, v, b, effet)."""
    effect = 0
    if isinstance(value, (tuple, list)) and len(value) == 2:
        value, name = value
        if name not in EFFECTS:
            raise ValueError(f'effet inconnu : {str(name)[:20]}')
        effect = EFFECTS[name]
    if value is None:
        value = 'noir'
    return (*rgb(value), effect)


def scale(level):
    """0 = rouge, 0,5 = jaune, 1 = vert."""
    level = max(0.0, min(1.0, level))
    return (255, int(200 * level * 2), 0) if level < 0.5 else (int(255 * (2 - 2 * level)), 200, 0)


def measure(mode, data):
    """Couleur et effet pour un mode lié à une mesure."""
    grey = (30, 30, 30, 0)
    if mode == 'batterie':
        if data['batterie'] is None:
            return grey
        return (*scale((data['batterie'] - 10) / 80), 1 if data['charge'] else 0)
    if mode == 'cpu':
        return (*scale(1 - data['cpu'] / 100), 0)
    if mode == 'temp':
        return grey if data['temp'] is None else (*scale(1 - (data['temp'] - 40) / 40), 0)
    if mode == 'wifi':
        if data['wifi'] == 'AP':
            return 0, 0, 255, 0
        return (255, 0, 0, 2) if data['wifi'] is None else (*scale((data['wifi'] + 82) / 30), 0)
    if mode == 'usb':
        return {'CD': (0, 0, 255, 0), 'USB': (128, 0, 255, 1)}.get(data['usb'], (0, 0, 0, 0))
    return 0, 255, 0, 0


class Script:
    """Processus isolé, lancé seulement quand le mode script est choisi."""
    def __init__(self):
        self.code = None
        self.process = None
        self.error = ''
        self.dead = False

    def stop(self):
        if self.process:
            self.process.kill()
            self.process.wait()
            self.process.stdin.close()
            self.process.stdout.close()
            self.process = None
        self.code = None

    def fail(self, text):
        code = self.code
        self.stop()
        self.code, self.dead, self.error = code, True, text

    def ask(self, code, data):
        """Couleur voulue, ou None en cas d'erreur (voir .error)."""
        if code != self.code:
            self.stop()
            self.code, self.dead, self.error = code, False, ''
            # nobody, sans privilège possible ; les limites sont posées par run_script.
            self.process = subprocess.Popen(
                ['setpriv', '--no-new-privs', '--reuid=65534', '--regid=65534', '--clear-groups', sys.executable, '-I', '-B', os.path.abspath(__file__)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd='/', env={'PATH': '/usr/bin'})
            self.send(code)
            if self.read(8) is None and not self.dead:
                self.fail('Le script ne démarre pas')
        if self.dead:
            return None
        self.send(data)
        answer = self.read(2)
        if self.dead:
            return None
        if answer is None:
            self.fail('Le script est trop lent, il a été arrêté')
            return None
        self.error = answer.get('error', '')
        return answer.get('led')

    def send(self, value):
        try:
            self.process.stdin.write(json.dumps(value).encode() + b'\n')
            self.process.stdin.flush()
        except (OSError, AttributeError):
            pass  # Le prochain read() constate l'arrêt

    def read(self, timeout):
        end, buf = time.monotonic() + timeout, b''
        fd = self.process.stdout.fileno()
        while time.monotonic() < end:
            if not select.select([fd], [], [], max(0, end - time.monotonic()))[0]:
                break
            data = os.read(fd, 4096)
            buf += data
            if buf.endswith(b'\n') or not data or len(buf) > 8192:
                try:
                    answer = json.loads(buf)
                except ValueError:
                    answer = {'fatal': "Le script s'est arrêté"}
                if 'fatal' in answer:
                    self.fail(str(answer['fatal'])[:200])
                    return None
                return answer
        return None


def run_script():
    """Côté isolé."""
    import resource  # pylint: disable=import-outside-toplevel
    import traceback  # pylint: disable=import-outside-toplevel
    out = os.fdopen(os.dup(1), 'w')
    os.dup2(2, 1)
    os.nice(10)
    for name, value in (('AS', 256 << 20), ('NPROC', 0), ('FSIZE', 0), ('NOFILE', 16), ('CORE', 0)):
        resource.setrlimit(getattr(resource, 'RLIMIT_' + name), (value, value))

    def say(**answer):
        out.write(json.dumps(answer) + '\n')
        out.flush()

    def explain(error):
        line = error.lineno if isinstance(error, SyntaxError) else next(
            (f.lineno for f in reversed(traceback.extract_tb(error.__traceback__)) if f.filename == 'script'), None)
        text = error.msg if isinstance(error, SyntaxError) else str(error)
        return (f'Ligne {line} : ' if line else '') + f'{type(error).__name__} {text}'[:150]
    source = json.loads(sys.stdin.readline())
    space = {'__name__': 'script'}
    try:
        exec(compile(source, 'script', 'exec'), space)  # pylint: disable=exec-used
        led = space.get('led')
        if not callable(led):
            raise ValueError('il manque la fonction led(e)')
    except Exception as error:  # pylint: disable=broad-except
        say(fatal=explain(error))
        return
    say(ready=1)
    for line in sys.stdin:
        try:
            say(led=result(led(json.loads(line))))
        except Exception as error:  # pylint: disable=broad-except
            say(error=explain(error), led=None)


if __name__ == '__main__':
    run_script()
