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

## Service

`portable-api.service` (`api.py`) gère les réglages et le Wi-Fi. Journal : `journalctl -u portable-api`.
Configuration Wi-Fi d'avant l'installation : `/etc/wpa_supplicant/wpa_supplicant-wlan0.conf.portable-orig`.

Retirer l'interface : `bash /usr/share/kvmd/extras/portable/portable-web.sh retirer`
Accueil d'origine : `/index.html`
