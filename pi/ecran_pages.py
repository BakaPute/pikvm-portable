"""Pages livrées avec l'écran. Un module externe suit exactement le même modèle."""
import json
import os
import socket
import time
from pathlib import Path
from urllib.parse import urlencode

from commun import Refus, UnixHTTP, need, run
from suivi import duration
from voyant import COLORS, MODES
from ecran import Page, action, address, bascule, choix, cpu, heat, info, lien, memory, nombre, saisie

IMAGES = ('.iso', '.img', '.raw', '.dd', '.bin', '.ima', '.vfd')
ICONS = {
    'wifi': '''

     ######
   ##      ##
  #          #
 #   ######   #
    #      #
   #        #
      ####
     #    #

       ##
       ##
''',
    'iso': '''

     ######
   ##      ##
  #    ###   #
  #       #  #
 #         #  #
 #    ##   #  #
 #   #  #     #
 #   #  #     #
 #    ##      #
 #            #
  #          #
  #          #
   ##      ##
     ######''',
    'kvm': '''

 ##############
 #            #
 #            #
 #            #
 #            #
 #            #
 #            #
 ##############
       ##
       ##
    ########

''',
    'ecran': '''

      ####
   # #    # #
  # #      # #
   #        #
  #          #
  #    ##    #
  #    ##    #
  #          #
   #        #
  # #      # #
   # #    # #
      ####

''',
}


def size(value):
    for unit in ('o', 'Ko', 'Mo', 'Go'):
        if value < 1000 or unit == 'Go':
            return f'{value:.1f} {unit}'.replace('.', ',') if unit == 'Go' and value < 10 else f'{value:.0f} {unit}'
        value /= 1000
    return ''


def kvmd(method, path, **params):
    """Appelle PiKVM ; ses refus sont montrés tels quels."""
    conn = UnixHTTP('localhost')
    try:
        conn.request(method, path + ('?' + urlencode(params) if params else ''))
        answer = conn.getresponse()
        data = json.loads(answer.read() or b'{}')
    except (OSError, ValueError) as error:
        raise Refus('PiKVM ne répond pas encore') from error
    finally:
        conn.close()
    need(answer.status == 200, (data.get('result') or {}).get('error_msg', 'PiKVM a refusé'))
    return data.get('result') or {}


def quietly(method, path):
    try:
        return kvmd(method, path)
    except Refus:
        return {}


def pages(ui):
    wifi, iso, cle = ui.wifi, ui.iso, ui.iso.cle

    def here():
        return wifi.HOTSPOT_IP if wifi.hotspot else address()

    # ===== Accueil =====

    def home_card():
        ssid = 'Pas de Wi-Fi'
        if wifi.hotspot:
            ssid = f"Point d'accès {wifi.hotspot['ssid']}"
        elif not wifi.problem:
            ssid = wifi.now()[0] or ssid
        temp = heat()
        return 'a', time.strftime('%H:%M'), here() or 'Hors ligne', ssid, f'{temp:.0f}°C' if temp is not None else '', f'CPU {cpu()}%'

    def web_qr():
        ip = here()
        need(ip, 'Le Pi n\'a pas d\'adresse')
        ui.qr(f'https://{ip}/', ['Page web', '', *([ip[:12], ip[12:]] if len(ip) > 12 else [ip])])

    def help_text():
        ui.show("Mode d'emploi", [
            'Accueil, clic : pages', 'Tourner : naviguer', 'Clic : ouvrir, valider', 'Appui 0,5 s : retour',
            'Tourner vite : par 10', 'Appui 3 s : éteindre', '',
            'Appuyer + tourner :', ' accueil : luminosité', ' liste : sauter de 4', ' saisie : abc/ABC/123', '',
            'Saisie, appui 0,5 s :', ' efface une lettre', 'Réglage, appui 0,5 s :', ' annule', 'QR : clic = inverser'])

    def home_menu():
        return [action('QR de la page web', web_qr), action('QR du Wi-Fi', wifi_qr), action("Mode d'emploi", help_text),
                action('Éteindre', ui.power_off, 'Éteindre le PiKVM ?')]

    # ===== Wi-Fi =====

    def wifi_card():
        if wifi.hotspot:
            return 'i', wifi.hotspot['ssid'], "Partage actif", "Mot de passe :", wifi.hotspot['password'], wifi.HOTSPOT_IP
        need(not wifi.problem, wifi.problem)
        ssid, details = wifi.now()
        if not ssid:
            return 'i', 'Non connecté', 'Clic : choisir', 'un réseau'
        return 'i', ssid, address(), *details

    def wifi_qr():
        if wifi.hotspot:
            ssid, password = wifi.hotspot['ssid'], wifi.hotspot['password']
        else:
            ssid = wifi.now()[0]
            need(ssid, 'Le Pi n\'est pas connecté')
            password = wifi.password(ssid)
            if password is None:
                ui.publish('motdepasse', ssid, [
                    saisie('Saisir la clé', lambda v: (wifi.keep(ssid, v), wifi_qr())[1], 'Mot de passe'), info('Mot de passe inconnu')])
                ui.link.send('G', b'mmotdepasse')
                return
        ui.qr(wifi_code(ssid, password), ['Wi-Fi', '', ssid[:12], ssid[12:24], '', 'Scanne pour', 'te connecter'])

    def join(data):
        ui.busy(f"Connexion à {data['ssid']}")
        wifi.connect({**data, 'local': True})
        while wifi.job['state'] == 'connecting':
            time.sleep(0.3)
        need(wifi.job['state'] == 'done', wifi.job.get('message', 'Échec'))
        ui.link.send('G', b'mwifi')
        return wifi.job['message']

    def known(network):
        data = {'id': network['id'], 'ssid': network['ssid']}

        def raise_priority():
            ids = [n['id'] for n in wifi.networks()]
            ids.remove(network['id'])
            wifi.order({'ids': [network['id'], *ids]})
            return 'Passe en premier'

        def forget():
            wifi.forget(data)
            ui.back()
            return 'Réseau oublié'
        rows = [] if network['current'] and not wifi.hotspot else [action('Se connecter', lambda: join(data))]
        rows.append(action('Mettre en premier', raise_priority))
        if not network['current']:
            rows.append(action('Oublier', forget, f"Oublier {network['ssid']} ?"))
        return rows

    def known_list():
        return [lien(n['ssid'], lambda n=n: known(n), '●' if n['current'] else '', key=f"n{n['id']}") for n in wifi.networks()] or [info('Aucun réseau')]

    def scan():
        saved = {n['ssid']: n for n in wifi.networks()}
        rows = []
        for n in wifi.scan():
            ssid, data = n['ssid'], {'ssid': n['ssid'], 'security': n['security']}
            if ssid in saved:
                if not saved[ssid]['current']:
                    rows.append(action(ssid, lambda s=saved[ssid]: join({'id': s['id'], 'ssid': s['ssid']}), value='connu'))
            elif n['security'] == 'open':
                rows.append(action(ssid, lambda d=data: join(d), f'{ssid} est ouvert. Se connecter ?', 'ouvert'))
            elif n['security'] != 'unsupported':
                rows.append(saisie(ssid, lambda v, d=data: join({**d, 'password': v}), 'Mot de passe'))
        return rows or [info('Aucun autre réseau')]

    def toggle_hotspot(on):
        if on:
            ui.busy("Création du point d'accès")
            wifi.hotspot_on()
            wifi_qr()
        else:
            ui.busy('Retour au Wi-Fi')
            wifi.hotspot_off()
            return "Point d'accès arrêté"
        return None

    def wifi_menu():
        need(not wifi.problem, wifi.problem)
        networks = wifi.networks()
        return [action('QR de connexion', wifi_qr), action('QR de la page web', web_qr),
                lien('Changer de réseau', scan, title='Réseaux', key='scan'), lien('Réseaux connus', known_list, len(networks), key='connus'),
                bascule("Point d'accès", wifi.hotspot, toggle_hotspot)]

    # ===== ISO =====

    def attached():
        mode, path = iso.mode()
        if mode != 'image':
            return mode, ''
        base = str(iso.base()) + '/'
        return mode, path.removeprefix(base)

    def iso_card():
        mode, image = attached()
        if mode == 'disk':
            count = iso.counters()
            return 'i', 'Stockage prêté', 'Le PC gère les images', f"Lu     {size(count['read'])}", f"Écrit  {size(count['written'])}"
        need(iso.mounted(), 'Stockage indisponible')
        files = [f for f in iso.listing() if not f['dir'] and f['path'].lower().endswith(IMAGES)]
        stat = os.statvfs(iso.base())
        return ('i', os.path.basename(image) or 'Rien de branché', 'Branchée au PC' if image else 'Clic : choisir',
                'Clé USB branchée' if cle.on else f"{len(files)} image{'s' if len(files) > 1 else ''}", f'{size(stat.f_bavail * stat.f_frsize)} libres')

    def launch(path, cdrom):
        before = iso.lun_flag('cdrom')
        if iso.mode()[0] == 'image':
            kvmd('POST', '/msd/set_connected', connected=0)
        kvmd('POST', '/msd/set_params', image=path, cdrom=int(cdrom), rw=0)
        kvmd('POST', '/msd/set_connected', connected=1)
        if before != cdrom and iso.settings().get('replug', True):
            iso.replug()
        ui.link.send('G', b'miso')
        return f'{os.path.basename(path)} branchée'

    def eject():
        kvmd('POST', '/msd/set_connected', connected=0)
        return 'Image éjectée'

    def usb_mode(on):
        iso.usb({'on': on, 'eject': True})
        return ui.wait_iso()

    def file_menu(path):
        name = os.path.basename(path)

        def rename(value):
            iso.rename({'path': path, 'name': value})
            ui.back()
            return 'Renommé'

        def remove():
            iso.delete({'paths': [path]})
            ui.back()
            return 'Supprimé'

        def move(folder):
            iso.move({'paths': [path], 'dir': folder})
            ui.back()
            ui.back()
            return 'Déplacé'

        def folders():
            names = [f['path'] for f in iso.listing() if f['dir'] and not (f['path'] + '/').startswith(path + '/')]
            return [action('Toutes les images', lambda: move(''), key='racine')] + [
                action(n, lambda n=n: move(n)) for n in sorted(names, key=str.casefold) if n != os.path.dirname(path)]
        rows = []
        if (iso.base() / path).is_file():
            if name.lower().endswith(IMAGES):
                cd = {'cdrom': True, 'flash': False}.get(iso.settings().get('drive'), name.lower().endswith('.iso'))
                rows += [action('Brancher en CD' if cd else 'Brancher en clé', lambda: launch(path, cd)),
                         action('Brancher en clé' if cd else 'Brancher en CD', lambda: launch(path, not cd))]
            rows.append(info('Taille', size((iso.base() / path).stat().st_size)))
        return rows + [lien('Déplacer vers', folders), saisie('Renommer', rename, 'Nouveau nom', name),
                       action('Supprimer', remove, f'Supprimer {name} ? C\'est définitif.')]

    def folder_menu(folder):
        need(iso.mode()[0] != 'disk', 'Le PC utilise le stockage')
        everything = iso.listing()
        inside = sorted((f for f in everything if os.path.dirname(f['path']) == folder), key=lambda f: (not f['dir'], os.path.basename(f['path']).casefold()))
        rows = []
        for f in inside:
            name = os.path.basename(f['path'])
            if f['dir']:
                count = sum(1 for g in everything if not g['dir'] and g['path'].startswith(f['path'] + '/'))
                rows.append(lien(name + '/', lambda p=f['path']: folder_menu(p), count, title=name))
            else:
                rows.append(lien(name, lambda p=f['path']: file_menu(p), title=name))

        def create(value):
            iso.mkdir({'dir': folder, 'name': value})
            return 'Dossier créé'
        rows.append(saisie('+ Nouveau dossier', create, 'Nom du dossier', key='nouveau'))
        if folder:
            rows.append(lien('Gérer ce dossier', lambda: file_menu(folder), title=os.path.basename(folder), key='gerer'))
        return rows

    def recent_menu():
        known = {f['path'] for f in iso.listing()}
        return [lien(os.path.basename(p), lambda p=p: file_menu(p), title=os.path.basename(p), key=p) for p in iso.recent if p in known] or [info('Aucune pour le moment')]

    def key_create(amount):
        cle.create({'size': amount})
        message = ui.wait_iso(cle)
        ui.back()
        return message

    def key_switch(on):
        if on:
            cle.plug()
        else:
            cle.unplug()
        return 'Clé branchée au PC' if on else 'Clé débranchée'

    def key_menu():
        weight = cle.weight()
        if not weight:
            need(iso.mounted(), 'Stockage indisponible')
            stat = os.statvfs(iso.base())
            room = stat.f_bavail * stat.f_frsize - iso.MARGIN
            return [info('Choisis la taille')] + [action(name, lambda v=v: key_create(v), f'Créer une clé de {name} ? Le KVM peut se couper quelques secondes.')
                                                  for name, v in (('512 Mo', 1 << 29), ('1 Go', 1 << 30), ('2 Go', 1 << 31), ('4 Go', 1 << 32), ('8 Go', 1 << 33)) if v < room]
        view = cle.view()
        count = sum(not f['dir'] for f in view.get('files', []))
        return [bascule('Branchée au PC', cle.on, key_switch), info('Fichiers', count), info('Libre', size(view.get('free', 0))), info('Taille', size(weight))]

    def iso_menu():
        mode, image = attached()
        rows = []
        if mode == 'image':
            rows.append(action('Éjecter', eject, value=os.path.basename(image)[:9], key='ejecter'))
        if mode != 'disk':
            rows.append(lien('Choisir une image', lambda: folder_menu(''), title='Images', key='images'))
            rows.append(lien('Récentes', recent_menu, key='recentes'))
            rows.append(lien('Clé USB', key_menu, 'branchée' if cle.on else '', key='cle'))
        ready = iso.mounted() and iso.mounted()[1] in ('exfat', 'fuseblk')
        if ready or mode == 'disk':
            rows.append(bascule('Prêter au PC', mode == 'disk', usb_mode))
        else:
            rows.append(info('Prêt : à préparer'))
            rows.append(info('depuis la page web'))
        return rows + [action("Reconnecter l'USB", lambda: (iso.replug(), 'Prise reconnectée')[1])]

    # ===== KVM =====

    def kvm_card():
        source = ((quietly('GET', '/streamer').get('streamer') or {}).get('source') or {})
        picture = 'Vidéo coupée'
        if source:
            r = source.get('resolution') or {}
            picture = f"HDMI {r.get('width', '?')}x{r.get('height', '?')}" if source.get('online') else 'Pas de signal'
        leds = (quietly('GET', '/hid').get('keyboard') or {}).get('leds') or {}
        on = ' '.join(k for k, n in (('MAJ', 'caps'), ('NUM', 'num')) if leds.get(n))
        return 'i', picture, 'PC relié en USB' if iso.pc() else 'Pas de PC en USB', on or 'Clic : touches'

    def key(*names):
        def press():
            if len(names) > 1:
                kvmd('POST', '/hid/events/send_shortcut', keys=','.join(names))
            else:
                kvmd('POST', '/hid/events/send_key', key=names[0])
            return 'Envoyé'
        return press

    def wheel():
        def relay(kind, value):
            if kind in ('r', 'R'):
                name = ('ArrowDown' if value > 0 else 'ArrowUp') if kind == 'r' else ('ArrowRight' if value > 0 else 'ArrowLeft')
                for _ in range(min(8, abs(value))):
                    kvmd('POST', '/hid/events/send_key', key=name)
            elif kind == 'c':
                kvmd('POST', '/hid/events/send_key', key='Enter')
        ui.control('Molette > PC', ['Tourner : haut / bas', 'Clic : Entrée', 'Appuyer + tourner :', '  gauche / droite', 'Appui 0,5 s : quitter'], relay)

    def keys():
        rows = [('Échap', 'Escape'), ('Suppr', 'Delete'), ('F2', 'F2'), ('F8', 'F8'), ('F9', 'F9'), ('F10', 'F10'), ('F11', 'F11'), ('F12', 'F12'),
                ('Entrée', 'Enter'), ('Tab', 'Tab'), ('Espace', 'Space'), ('Ctrl+Alt+Suppr', 'ControlLeft', 'AltLeft', 'Delete'),
                ('Alt+F4', 'AltLeft', 'F4'), ('Alt+Tab', 'AltLeft', 'Tab'), ('Windows', 'MetaLeft'), ('Verrouiller', 'MetaLeft', 'KeyL')]
        return [action(name, key(*codes)) for name, *codes in rows]

    def kvm_menu():
        rows = [action('Molette vers le PC', wheel), lien('Envoyer une touche', keys)]
        jiggler = quietly('GET', '/hid').get('jiggler') or {}
        if jiggler.get('enabled'):
            rows.append(bascule('Anti-veille PC', jiggler.get('active'), lambda on: kvmd('POST', '/hid/set_params', jiggler=int(on)) and None))
        return rows + [action("Reconnecter l'USB", lambda: (iso.replug(), 'Prise reconnectée')[1]),
                       action('Redémarrer KVM', restart_kvm, 'Redémarrer le service KVM ?')]

    def restart_kvm():
        need(run('systemctl', 'restart', 'kvmd.service', timeout=120).returncode == 0, 'Redémarrage refusé')
        return 'KVM redémarré'

    # ===== Batterie =====

    def battery_card():
        b, rate = ui.battery, ui.suivi.rate()
        volts = f"{b['volts']:.2f} V" if b else ''
        watts = ui.suivi.watts(rate, b['volts']) if b else None
        return 'b', ui.autonomy(), (volts + (f'  {watts:.1f} W' if watts else f'  {rate:+.0f} %/h' if rate else '')
                                    + ('  ÉCO' if ui.eco else '')).replace('.', ',')

    def battery_menu():
        b, follow = ui.battery, ui.suivi
        if not b:
            return [info('Jauge non lue')]
        rate, values = follow.rate(), follow.settings()
        full, _ = follow.endurance()
        rows = [bascule('Mode économie', ui.eco, eco), info('Charge', f"{b['percent']:.0f} %"), info('Tension', f"{b['volts']:.2f} V".replace('.', ','))]
        if rate is not None:
            rows.append(info('Rythme', f'{rate:+.1f} %/h'.replace('.', ',')))
        rows.append(info('Autonomie', duration(full) if full else 'à mesurer'))
        return rows + [nombre('Alerte à', values.get('alert', 20), battery_set('alert'), 0, 50, 1, '%'),
                       nombre('Économie à', values.get('eco_at', 15), battery_set('eco_at'), 0, 50, 1, '%'),
                       nombre('Arrêt auto', ui.config()['low'], lambda v: ui.configure(low=v), 0, 30, 1, '%', key='arret'),
                       info('0 = jamais')]

    def eco(on):
        # Arrêté au-dessus du seuil : il pourra encore s'activer tout seul plus bas.
        low = ui.battery and ui.battery['percent'] <= ui.suivi.settings().get('eco_at', 15) + 3
        ui.suivi.choose({'mode': 'on' if on else 'off' if low else 'auto'})

    def battery_set(key):
        return lambda value: ui.set_module({'id': 'batterie', 'key': key, 'value': value}) and None

    # ===== Système =====

    def system_card():
        used, total = memory()
        temp = heat() or 0
        root = os.statvfs('/')
        disk = 100 - 100 * root.f_bavail // root.f_blocks
        load = cpu()
        return ('g', 'CPU', str(load), f'{load}%', 'RAM', str(100 * used // total), f'{used}Mo', 'Temp', str(round(temp * 100 / 85)), f'{temp:.0f}°C',
                'Carte', str(disk), f'{disk}%')

    def update_menu():
        s = ui.maj.check()
        latest, mine = s['latest'], s['installed']['date']
        rows = [info('Installée', time.strftime('%d/%m %Hh%M', time.localtime(mine)) if mine else '?')]
        if s['job']['state'] == 'run' or not latest:
            return rows + [info('Mise à jour en cours')]
        if latest['available']:
            return rows + [info('Publiée', time.strftime('%d/%m %Hh%M', time.localtime(latest['date']))),
                           action('Installer', update_start, 'Installer ? Environ 3 minutes, ne coupe pas.')]
        return rows + [info("Version d'essai" if latest['trial'] else 'Tout est à jour'), action('Vérifier', update_check)]

    def update_check():
        latest = ui.maj.check({'force': True})['latest']
        return 'Nouvelle version' if latest['available'] else 'Rien de nouveau'

    def update_start():
        ui.maj.start()
        ui.home()

    def system_menu():
        minutes = int(float(Path('/proc/uptime').read_text().split()[0])) // 60
        return [action('Éteindre', ui.power_off, 'Éteindre le PiKVM ?'), action('Redémarrer le Pi', ui.reboot, 'Redémarrer le Pi ?'),
                action('Redémarrer KVM', restart_kvm, 'Redémarrer le service KVM ?'),
                lien('Mise à jour', update_menu, key='maj'), info('Nom', socket.gethostname()[:14]), info('Adresse', address()[:15] or 'aucune'),
                info('Allumé', f'{minutes // 1440}j {minutes // 60 % 24}h{minutes % 60:02d}')]

    # ===== Réglages de l'écran =====

    def screen_card():
        c = ui.config()
        off = c['off']
        return 'i', "Réglages", f"Luminosité {c['light']} %", 'Veille ' + (f'{off // 60} min' if off >= 60 else f'{off} s' if off else 'jamais'), f'Version {ui.version}'

    def sleep_menu():
        now = ui.config()['off']
        return [choix(name, now == value, lambda v=value: ui.configure(off=v, dim=min(60, v // 2))) for name, value in
                (('30 secondes', 30), ('1 minute', 60), ('5 minutes', 300), ('15 minutes', 900), ('Jamais', 0))]

    def visible_menu():
        shown = ui.visible()

        def toggle(name):
            def change(on):
                hidden = [p for p in ui.config()['hidden'] if p != name]
                ui.arrange(hidden=hidden if on else hidden + [name])
            return change
        return [bascule(ui.pages[p].title, p in shown, toggle(p), key=p) for p in ui.ordered() if p not in ('accueil', 'ecran')]

    def led_menu():
        c = ui.config()
        rows = [bascule('Allumé', c['led'], lambda on: ui.configure(led=on))]
        if not c['led']:
            return rows
        rows += [lien('Suit', led_modes, MODES[c['led_mode']][:9]),
                 nombre('Luminosité', c['led_light'], lambda v: ui.configure(led_light=v), 1, 100, 1, '%', live=lambda v: ui.try_out(led_light=v), key='force')]
        if c['led_mode'] == 'fixe':
            rows += [lien('Couleur', led_colors), lien('Effet', led_effects)]
        return rows

    def led_modes():
        now = ui.config()['led_mode']
        return [choix(name, now == mode, lambda m=mode: ui.configure(led_mode=m)) for mode, name in MODES.items()]

    def led_colors():
        now = ui.config()['led_color']
        return [choix(name.capitalize(), now == f'#{value:06x}', lambda v=value: ui.configure(led_color=f'#{v:06x}'))
                for name, value in COLORS.items() if value]

    def led_effects():
        now = ui.config()['led_effect']
        return [choix(name, now == i, lambda i=i: ui.configure(led_effect=i)) for i, name in enumerate(('Fixe', 'Respiration', 'Clignotement', 'Arc-en-ciel'))]

    def speed_menu():
        now = ui.config()['speed']
        return [choix(name, now == i, lambda i=i: ui.configure(speed=i)) for i, name in enumerate(('Toujours de 1', 'Calme', 'Normale', 'Rapide'))]

    def home_delay_menu():
        now = ui.config()['home']
        return [choix(name, now == value, lambda v=value: ui.configure(home=v)) for name, value in
                (('5 secondes', 5), ('10 secondes', 10), ('20 secondes', 20), ('30 secondes', 30), ('1 minute', 60), ('Jamais', 0))]

    def screen_menu():
        c = ui.config()
        return [nombre('Luminosité', c['light'], lambda v: ui.configure(light=v), 1, 100, 1, '%', live=lambda v: ui.try_out(light=v)),
                lien('Mise en veille', sleep_menu), lien('Retour accueil', home_delay_menu, f"{c['home']} s" if c['home'] else 'non', key='retour'), lien('Pages affichées', visible_menu, len(ui.visible())),
                bascule('Molette inversée', c['reverse'], lambda on: ui.configure(reverse=on)),
                bascule('Écran retourné', c['rotate'], lambda on: ui.configure(rotate=on)),
                lien('Voyant', led_menu), lien('Vitesse de réglage', speed_menu),
                action("Mode d'emploi", help_text), info('Version', ui.version)]

    return [
        Page('accueil', socket.gethostname()[:16], home_card, home_menu, every=5),
        Page('wifi', 'Wi-Fi', wifi_card, wifi_menu, ICONS['wifi'], every=6),
        Page('iso', 'Images ISO', iso_card, iso_menu, ICONS['iso']),
        Page('kvm', 'KVM', kvm_card, kvm_menu, ICONS['kvm']),
        Page('batterie', 'Batterie', battery_card, battery_menu, every=5),
        Page('systeme', 'Système', system_card, system_menu, every=8),
        Page('ecran', 'Écran', screen_card, screen_menu, ICONS['ecran'], every=20),
    ]


def wifi_code(ssid, password):
    def clean(text):
        return ''.join('\\' + c if c in '\\;,:"' else c for c in text)
    if not password:
        return f'WIFI:T:nopass;S:{clean(ssid)};;'
    return f'WIFI:T:WPA;S:{clean(ssid)};P:{clean(password)};;'
