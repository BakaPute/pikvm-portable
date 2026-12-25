"""Sauvegarde et restauration des réglages, dans un seul fichier.

Sans mot de passe, le fichier ne contient aucun secret. Avec un mot de passe, il
contient aussi le Wi-Fi et tout est chiffré (AES-256, clé dérivée par PBKDF2,
contenu authentifié : un fichier modifié est refusé).
"""
import base64
import hashlib
import hmac
import json
import os
import re
import subprocess
import time
import zlib

from commun import Refus, need

FORMAT = 'pikvm-portable'
ROUNDS = 300000
BIGGEST = 4 << 20
LABELS = {'reglages': 'Réglages des modules', 'ecran': "Réglages de l'écran et du voyant", 'raccourcis': 'Raccourcis du KVM',
          'appareil': 'Nom, fuseau horaire et services', 'wifi': 'Réseaux Wi-Fi', 'batterie': 'Historique de la batterie'}


def openssl(data, key, decrypt=False):
    try:
        done = subprocess.run(['openssl', 'enc', '-aes-256-cbc', '-pbkdf2', '-iter', '1000', '-pass', 'env:PORTABLE_KEY', *(['-d'] if decrypt else [])],
                              input=data, capture_output=True, timeout=30, check=False, env={**os.environ, 'PORTABLE_KEY': key.hex()})
    except (OSError, subprocess.SubprocessError) as error:
        raise Refus('Le chiffrement ne fonctionne pas sur ce Pi') from error
    need(done.returncode == 0, 'Le fichier ne peut pas être déchiffré' if decrypt else 'Le chiffrement a échoué')
    return done.stdout


def keys(password, salt):
    whole = hashlib.pbkdf2_hmac('sha256', password.encode(), salt, ROUNDS, 64)
    return whole[:32], whole[32:]


def lock(data, password):
    salt = os.urandom(16)
    key, seal = keys(password, salt)
    box = openssl(zlib.compress(json.dumps(data, ensure_ascii=False).encode()), key)
    return {'salt': salt.hex(), 'box': base64.b64encode(box).decode(), 'mac': hmac.new(seal, box, 'sha256').hexdigest()}


def unlock(file, password):
    need(password, 'Ce fichier est protégé. Entre son mot de passe.')
    try:
        box, salt, mac = base64.b64decode(file['box']), bytes.fromhex(file['salt']), str(file['mac'])
    except (KeyError, ValueError, TypeError) as error:
        raise Refus('Fichier abîmé') from error
    key, seal = keys(password, salt)
    need(hmac.compare_digest(hmac.new(seal, box, 'sha256').hexdigest(), mac), 'Mot de passe incorrect, ou fichier abîmé')
    return json.loads(zlib.decompressobj().decompress(openssl(box, key, True), BIGGEST))


def networks(text):
    """Réseaux du fichier de wpa_supplicant."""
    rows = []
    for block in re.findall(r'(?ms)^\s*network=\{(.*?)^\s*\}', text):
        row = dict(re.findall(r'(?m)^\s*([a-z0-9_]+)=(.*?)\s*$', block))
        name = row.get('ssid', '')
        try:
            ssid = name[1:-1].encode() if name.startswith('"') else bytes.fromhex(name)
        except ValueError:
            continue
        if ssid and row.get('mode') != '2':
            rows.append({'ssid': ssid.hex(), **{k: row[k] for k in ('psk', 'key_mgmt', 'scan_ssid', 'ieee80211w', 'priority') if k in row}})
    return rows


SAFE = {'ssid': r'([0-9a-f]{2}){1,32}', 'psk': r'"[\x20-\x7e]{8,63}"|[0-9a-fA-F]{64}', 'key_mgmt': r'NONE|SAE|WPA-PSK( WPA-PSK-SHA256)?( SAE)?',
        'scan_ssid': '[01]', 'ieee80211w': '[012]', 'priority': r'\d{1,4}'}


class Sauvegarde:
    """api : les fonctions du service dont on a besoin (réglages, Wi-Fi, écran...)."""
    def __init__(self, api):
        self.api = api

    # ===== Fabriquer =====

    def collect(self, secrets):
        api, saved = self.api, self.api.store()
        system = api.system()
        modules = json.loads(json.dumps(saved.get('modules', {})))
        if not secrets:
            modules.get('wifi', {}).pop('ap_password', None)
        data = {'reglages': {'modules': modules, 'power_save': saved.get('power_save')},
                'ecran': {**saved.get('ecran', {}), 'script': saved.get('led_script')},
                'raccourcis': saved.get('kvm_macros', []),
                'appareil': {'hostname': system['hostname'], 'timezone': system['timezone'], 'services': system['services'],
                             'regdom': (system['regdom'] or {}).get('value', ''), 'video': system['video'] or {}},
                'batterie': api.battery.export()}
        if secrets:
            try:
                rows = networks(api.wifi_file.read_text())
            except OSError:
                rows = []
            data['wifi'] = {'networks': rows, 'keys': saved.get('wifi_keys', {}), 'hotspot': saved.get('hotspot_key', '')}
        return data

    def export(self, data):
        password = str(data.get('password', ''))
        need(not password or len(password) >= 8, 'Mot de passe du fichier : 8 caractères au moins')
        content = self.collect(bool(password))
        file = {'format': FORMAT, 'version': 1, 'date': int(time.time()), 'name': content['appareil']['hostname'], 'locked': bool(password)}
        return {**file, **(lock(content, password) if password else {'data': content})}

    # ===== Lire =====

    @staticmethod
    def open(data):
        file = data.get('file')
        need(isinstance(file, dict) and file.get('format') == FORMAT, "Ce n'est pas une sauvegarde de PiKVM Portable")
        need(file.get('version') == 1, 'Cette sauvegarde vient d\'une version plus récente. Mets d\'abord le Pi à jour.')
        try:
            content = unlock(file, str(data.get('password', ''))) if file.get('locked') else file.get('data')
        except (ValueError, zlib.error) as error:
            raise Refus('Fichier abîmé') from error
        need(isinstance(content, dict), 'Fichier abîmé')
        return file, {k: v for k, v in content.items() if k in LABELS}

    def read(self, data):
        file, content = self.open(data)
        details = {'raccourcis': lambda v: f'{len(v)} raccourci(s)', 'wifi': lambda v: f"{len(v['networks'])} réseau(x). Ceux déjà connus du Pi ne sont pas modifiés",
                   'appareil': lambda v: f"« {v['hostname']} », {v['timezone']}", 'batterie': lambda v: f"{len(v['runs'])} utilisation(s)"}
        rows = []
        for key, label in LABELS.items():
            if key in content:
                try:
                    detail = details[key](content[key]) if key in details else ''
                except (KeyError, TypeError) as error:
                    raise Refus('Fichier abîmé') from error
                rows.append({'id': key, 'label': label, 'detail': detail})
        return {'date': int(file.get('date') or 0), 'name': str(file.get('name', ''))[:32], 'sections': rows}

    # ===== Remettre =====

    def restore(self, data):
        _, content = self.open(data)
        chosen = [k for k in LABELS if k in content and k in (data.get('sections') or [])]
        need(chosen, 'Choisis au moins une chose à remettre')
        need(self.api.maj.job['state'] != 'run', 'Une mise à jour est en cours')
        results = []
        for key in chosen:
            try:
                skipped = getattr(self, 'put_' + key)(content[key]) or ''
                results.append({'label': LABELS[key], 'ok': True, 'text': skipped})
            except Refus as error:
                results.append({'label': LABELS[key], 'ok': False, 'text': str(error)})
            except Exception as error:  # pylint: disable=broad-except
                print('Restauration:', key, type(error).__name__, error, flush=True)
                results.append({'label': LABELS[key], 'ok': False, 'text': 'Contenu illisible, laissé de côté'})
        return {'results': results}

    @staticmethod
    def left(count):
        return f'{count} valeur(s) inconnue(s) de cette version, ignorée(s)' if count else ''

    def put_reglages(self, value):
        api, ignored, good = self.api, 0, {}
        schemas = api.schemas()
        for module, values in value['modules'].items():
            known = {f['key']: f for f in schemas.get(module, {}).get('settings', [])}
            for key, one in values.items():
                try:
                    need(key in known, '')
                    api.check_value(known[key], one)
                    good.setdefault(module, {})[key] = one
                except Refus:
                    ignored += 1
        old = api.store().get('modules', {})
        api.save_store('modules', {**old, **{m: {**old.get(m, {}), **v} for m, v in good.items()}})
        power = value.get('power_save')
        if isinstance(power, bool) and api.system()['power_save'] not in (None, power):
            api.set_system({'power_save': power})
        return self.left(ignored)

    def put_ecran(self, value):
        ecran, good, ignored = self.api.ecran, {}, 0
        order, hidden, script = (value.pop(k, None) for k in ('order', 'hidden', 'script'))
        for key, one in value.items():
            try:
                good.update(ecran.check({key: one}))
            except Refus:
                ignored += 1
        if good:
            ecran.configure(**good)
        if all(isinstance(p, list) and all(isinstance(x, str) for x in p) for p in (order, hidden)):
            ecran.arrange(order, hidden)
        if isinstance(script, str) and len(script) <= 8000:
            ecran.script.code = None
            self.api.save_store('led_script', script)
        return self.left(ignored)

    def put_raccourcis(self, value):
        self.api.set_macros({'macros': value})

    def put_appareil(self, value):
        api, failed = self.api, []
        now = api.system()

        def change(name, wanted, current, work):
            if wanted and wanted != current:
                try:
                    work()
                except Refus:
                    failed.append(name)
        change('nom', value.get('hostname'), now['hostname'], lambda: api.set_system({'hostname': value['hostname']}))
        change('fuseau horaire', value.get('timezone'), now['timezone'], lambda: api.set_system({'timezone': value['timezone']}))
        change('pays du Wi-Fi', value.get('regdom'), (now['regdom'] or {}).get('value'), lambda: api.set_system({'regdom': value['regdom']}))
        change('vidéo', value.get('video'), now['video'], lambda: api.set_video(value['video']))
        for name, on in (value.get('services') or {}).items():
            if name in now['services'] and isinstance(on, bool) and on != now['services'][name]:
                try:
                    api.set_system({'service': name, 'enabled': on})
                except Refus:
                    failed.append(name)
        return 'Non repris : ' + ', '.join(failed) if failed else ''

    def put_wifi(self, value):
        wifi, added = self.api.wifi, 0
        with wifi.lock:
            wifi.free()
            known = {n['ssid'] for n in wifi.networks()}
            for row in value['networks']:
                need(isinstance(row, dict) and 'ssid' in row and all(k in SAFE and re.fullmatch(SAFE[k], str(v)) for k, v in row.items()), 'Réseau illisible, rien n\'a été ajouté')
            for row in value['networks']:
                if bytes.fromhex(row['ssid']).decode('utf-8', 'replace') in known:
                    continue
                new = wifi.ask('ADD_NETWORK')
                need(new.isdigit(), "Impossible d'ajouter un réseau")
                try:
                    if row.get('key_mgmt') == 'SAE':
                        wifi.do('SET sae_pwe 2')
                    for key, one in row.items():
                        wifi.do(f'SET_NETWORK {new} {key} {one}')
                except Refus:
                    wifi.ask(f'REMOVE_NETWORK {new}')
                    raise
                added += 1
            if added:
                wifi.save()
        passes = {s: p for s, p in value.get('keys', {}).items() if isinstance(p, str) and re.fullmatch(r'[\x20-\x7e]{8,63}', p)}
        if passes and self.api.modules()['wifi']['values'].get('keep', True):
            self.api.save_store('wifi_keys', {**passes, **self.api.store().get('wifi_keys', {})})
        hotspot = value.get('hotspot')
        if isinstance(hotspot, str) and re.fullmatch(r'[\x20-\x7e]{8,63}', hotspot) and not wifi.hotspot:
            self.api.save_store('hotspot_key', hotspot)
        return f'{added} réseau(x) ajouté(s)' if added else 'Tous étaient déjà connus'

    def put_batterie(self, value):
        self.api.battery.merge(value)
