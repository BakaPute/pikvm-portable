# Interface Portable : ajouter un module

Un module est un dossier `/usr/share/kvmd/extras/<nom>/` (minuscules, chiffres, `_`). Il apparaît dans le menu de gauche en moins de 30 s, sans redémarrage.

`manifest.yaml` :

    name: Mon module
    description: Une phrase pour l'accueil
    icon: modules/<nom>/icone.svg
    path: modules/<nom>
    place: 30          # ordre dans le menu, négatif = masqué
    enabled: true      # ou « daemon: mon-service » pour suivre un service systemd

Page simple : mettre `web/index.html` dans le dossier, elle est servie sur `/modules/<nom>/` derrière la connexion PiKVM.
Module avec serveur : ajouter `nginx.ctx-server.conf` (proxy, comme `extras/webterm`), tester nginx, puis `systemctl reload kvmd-nginx`.

## Réglages du module

Chaque nouveau module doit déclarer ses réglages dans son `manifest.yaml`. Son onglet apparaît alors tout seul dans Réglages :

    settings:
      - {key: taille, label: Taille, type: number, min: 1, max: 10, default: 5, unit: px}
      - {key: actif, label: Actif, type: switch, default: true, help: Texte d'aide}
      - {key: mode, label: Mode, type: select, default: a, options: [[a, Choix A], [b, Choix B]]}
      - {key: titre, label: Titre, type: text, default: ""}

La page du module lit ses valeurs avec `get("/modules")` de `/portable/ui.js`, clé `<nom>`, champ `values`.
Styles et composants communs : `/portable/ui.css` et `/portable/ui.js`. Valeurs enregistrées : `/etc/kvmd/portable.json`.

## Images ISO

Le bouton « Préparer » du menu ISO passe la partition des images en exFAT. PiKVM l'utilise normalement, et le mode clé USB la prête telle quelle au PC, jamais les deux à la fois. L'ancien `/etc/fstab` est gardé dans `/etc/fstab.portable-orig` (ne pas le remettre sans reformater la partition en ext4).
Après un redémarrage, le Pi reprend toujours la partition.

## Page sur l'écran du boîtier

Un module ajoute sa page en posant `ecran.py` dans son dossier (prise en compte : `systemctl restart portable-api`). Elle apparaît dans Réglages > Écran, où l'on choisit son ordre et si elle est affichée.

    from ecran import Page, action, bascule, choix, info, lien, nombre, saisie

    def pages(ecran):
        def carte():
            # 'i' : un titre et jusqu'à 4 lignes de 18 caractères. 'g' : jauges (nom, pourcentage, texte)
            return 'i', '21 °C', 'Relais ouvert'

        def menu():
            return [action('Appuyer sur Power', appuyer, 'Appuyer sur Power ?'),   # confirmation facultative
                    bascule('Relais', etat, changer),                              # changer(True ou False)
                    nombre('Durée', 5, regler, 1, 30, 1, 's'),
                    saisie('Nom', renommer),
                    lien('Plus', autre_menu), info('Version', '1.0')]

        return [Page('gpio', 'GPIO', carte, menu, icon='', every=5)]

Une action peut renvoyer un texte, affiché en bas de l'écran. `raise Refus('...')` (de `commun`) affiche un refus. `ecran.qr(texte, lignes)`, `ecran.show(titre, lignes)` et `ecran.busy(texte)` affichent un QR code, un texte et une attente. `icon` : 16 lignes de 16 caractères, `#` allumé.
Une page en erreur est ignorée et signalée dans Réglages > Écran, les autres continuent.

Le programme du RP2040 (`rp2040/ecran_rp2040.py`, assemblé par `rp2040/construire.py`) ne connaît aucun module : il n'a pas à changer.

## KVM

`modules/kvm` remplace la page KVM de PiKVM, qui reste disponible sur `/kvm/`. `link.js` porte l'état, le clavier et la souris (WebSocket `/api/ws`), `video.js` le H.264 (`/api/media/ws`, WebCodecs) et le MJPEG de secours, `view.js` le zoom, `pointer.js` la souris et les gestes, `keys.js` les touches et le texte, `app.js` les panneaux. Les raccourcis personnels sont dans `/etc/kvmd/portable.json`.

## Service

`portable-api.service` (`api.py`) gère l'écran, les réglages et le Wi-Fi. Journal : `journalctl -u portable-api`.
Configuration Wi-Fi d'avant l'installation : `/etc/wpa_supplicant/wpa_supplicant-wlan0.conf.portable-orig`.

Retirer l'interface : `bash /usr/share/kvmd/extras/portable/portable-web.sh retirer`
Accueil d'origine : `/index.html`
