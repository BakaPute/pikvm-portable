# 6. Ajouter un module

[← Dépannage](5-depannage.md) · [Accueil](../../README.md) · [Historique →](7-historique.md) · [English](../en/6-modules.md)

Un module est un dossier `/usr/share/kvmd/extras/<nom>/` (minuscules, chiffres, `_`). Il peut apporter une page web, des réglages et une page sur l'écran. Le menu le montre en moins de 30 s, sans redémarrage.

```
extras/gpio/
  manifest.yaml     nom, icône, réglages
  web/index.html    page web (facultative)
  ecran.py          page de l'écran (facultative)
```

Pour l'essayer, passe la carte en écriture avec `rw`, puis `ro` à la fin. Pour le garder dans ce dépôt, mets-le dans `pi/modules/` et ajoute son nom à `MODULES` dans `pi/install.in.sh`.

## La page web et les réglages

```yaml
name: GPIO
description: Une phrase pour l'accueil
icon: modules/gpio/icone.svg
path: modules/gpio
place: 30          # ordre dans le menu, négatif = masqué
enabled: true      # ou « daemon: mon-service » pour suivre un service systemd
settings:
  - {key: duree, label: Durée, type: number, min: 1, max: 30, default: 5, unit: s}
  - {key: actif, label: Actif, type: switch, default: true, help: Texte d'aide}
  - {key: mode, label: Mode, type: select, default: a, options: [[a, Choix A], [b, Choix B]]}
  - {key: titre, label: Titre, type: text, default: ""}
```

`web/index.html` est servi sur `/modules/gpio/`, derrière la connexion PiKVM. Les réglages ont automatiquement leur onglet dans **Réglages**.

Styles et fonctions communs : `/portable/ui.css` et `/portable/ui.js`. La page lit ses réglages ainsi :

```js
import {get} from "/portable/ui.js";
const {duree} = (await get("/modules")).gpio.values;
```

Un module avec son propre serveur ajoute un fichier `nginx.ctx-server.conf`, sur le modèle de `extras/webterm`.

## La page de l'écran

```python
from commun import Refus
from ecran import Page, action, bascule, choix, info, lien, nombre, saisie

def pages(ecran):
    def carte():
        # 'i' : un titre et jusqu'à 4 lignes de 18 caractères
        # 'g' : jauges, par groupes de trois (nom, pourcentage, texte)
        return 'i', '21 °C', 'Relais ouvert'

    def menu():
        return [action('Appuyer sur Power', appuyer, 'Appuyer sur Power ?'),  # confirmation facultative
                bascule('Relais', etat, changer),                             # changer(True ou False)
                nombre('Durée', 5, regler, 1, 30, 1, 's'),
                saisie('Nom', renommer),
                lien('Plus', autre_menu),
                info('Version', '1.0')]

    return [Page('gpio', 'GPIO', carte, menu, icon='', every=5)]
```

- Une action peut renvoyer un texte, affiché en bas de l'écran.
- `raise Refus('...')` affiche un refus.
- `ecran.qr(texte, lignes)`, `ecran.show(titre, lignes)` et `ecran.busy(texte)` affichent un QR code, un texte et une attente.
- `icon` : 16 lignes de 16 caractères, `#` pour un point allumé.

Prise en compte : `systemctl restart portable-api`. La page apparaît dans **Réglages > Écran**. Une page en erreur est ignorée et signalée au même endroit. Le RP2040 n'a pas à changer.
