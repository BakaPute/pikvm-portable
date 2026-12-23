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

Retirer l'interface : `bash /usr/share/kvmd/extras/portable/portable-web.sh retirer`
Accueil d'origine : `/index.html`
