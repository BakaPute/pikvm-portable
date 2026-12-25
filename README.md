<div align="center">

# PiKVM Portable

**Un KVM sur batterie qui tient dans la main : l'écran, le clavier et la souris d'un PC, depuis un navigateur ou un téléphone.**

Français · [English](README.en.md)

<img src="docs/images/photo-ecran.jpg" width="420" alt="Le boîtier en fonctionnement : Raspberry Pi Zero 2 W et écran du menu">

</div>

PiKVM Portable part de [PiKVM](https://pikvm.org) sur Raspberry Pi Zero 2 W et y ajoute une batterie, un petit écran avec une molette, et une interface web refaite. On branche un PC en HDMI et en USB, et on le contrôle à distance, même dans le BIOS ou sans système installé.

## Ce qu'il fait

| | |
|---|---|
| **KVM** | Image en H.264, clavier, souris, gestes tactiles, zoom, raccourcis, entrée dans le BIOS, texte collé |
| **Images ISO** | Envoi depuis le navigateur avec reprise, dossiers, démarrage d'un PC dessus, prêt du stockage par câble |
| **Clé USB virtuelle** | Des fichiers échangés dans les deux sens avec le PC contrôlé, pendant que le KVM et une image ISO fonctionnent |
| **Écran et molette** | Tout se pilote sans page web : Wi-Fi, ISO, KVM, batterie, système. QR codes de connexion |
| **Wi-Fi** | Changement de réseau depuis l'écran ou le web, point d'accès quand il n'y a rien autour |
| **Alimentation** | Allumage au bouton, arrêt propre puis coupure totale, arrêt automatique batterie faible |
| **Batterie** | Courbe de charge, autonomie mesurée, consommation estimée selon l'usage, alertes, mode économie |
| **Extensible** | Un module ajoute sa page web, ses réglages et sa page d'écran avec quelques fichiers |

<img src="docs/images/web-kvm.png" alt="La page KVM sur ordinateur">

<img src="docs/images/web-kvm-telephone.png" alt="La page KVM sur téléphone : pavé tactile, touches, raccourcis, images ISO">

<img src="docs/images/ecran-pages.png" alt="Pages de l'écran du boîtier">

<sub>Les captures viennent du banc de test : l'image du PC et les réseaux affichés sont fictifs.</sub>

## Le refaire en trois étapes

1. **[Fabriquer la carte](docs/fr/1-materiel.md)** : composants, schéma, câblage fil par fil et contrôles avant de brancher la batterie.
2. **[Préparer le RP2040](docs/fr/2-installation.md#2-préparer-le-rp2040)** : copier un seul fichier par USB.
3. **[Installer le Pi](docs/fr/2-installation.md#3-installer-sur-le-pi)** : flasher l'image officielle de PiKVM, puis lancer en root :

```
curl -fsSL https://raw.githubusercontent.com/BakaPute/pikvm-portable/main/install.sh | bash
```

Le script installe tout et redémarre le Pi. Relancer la même commande met à jour.

> [!WARNING]
> Ce montage utilise une batterie lithium-ion. Fais tous les contrôles du [guide matériel](docs/fr/1-materiel.md#contrôles-avant-la-première-mise-sous-tension) avant de la brancher, et ne laisse pas la première charge sans surveillance.

## Comprendre et s'y retrouver

| Guide | Pour |
|---|---|
| [1. Matériel](docs/fr/1-materiel.md) | Refaire la carte |
| [2. Installation](docs/fr/2-installation.md) | Installer, mettre à jour, retirer |
| [3. Utilisation](docs/fr/3-utilisation.md) | Les gestes, les pages, les réglages |
| [4. Fonctionnement](docs/fr/4-fonctionnement.md) | Comment les pièces travaillent ensemble |
| [5. Dépannage](docs/fr/5-depannage.md) | Retrouver un appareil qui marche |
| [6. Ajouter un module](docs/fr/6-modules.md) | Étendre le projet |
| [7. Historique](docs/fr/7-historique.md) | Ce qui a été essayé, gardé, abandonné, et pourquoi |

```
install.sh     installation en une commande
pi/            service et pages web installés sur le Pi
rp2040/        programme de l'écran et de l'alimentation, fichier .uf2 prêt à copier
materiel/      schéma et liste des connexions
tests/         vérifications et RP2040 émulé
docs/          guides en français et en anglais
```

## État de validation

| Partie | Sur le vrai appareil | Sur banc de test |
|---|:---:|:---:|
| Allumage, arrêt à la molette, coupure totale | ✅ | ✅ |
| Écran, molette, réglages, mise à jour du RP2040 | ✅ | ✅ |
| Interface web, KVM avec un vrai PC | ✅ | ✅ |
| Envoi et branchement d'images ISO | Partiel | ✅ |
| Clé USB virtuelle | ✅ | ✅ |
| Mise à jour depuis l'appareil | À confirmer | ✅ |
| Sauvegarde des réglages | À confirmer | ✅ |
| Prêt du stockage au PC, point d'accès Wi-Fi | À confirmer | ✅ |
| Fichier `.uf2` sur un RP2040 neuf | À confirmer | ✅ |
| `install.sh` sur une carte PiKVM neuve | À confirmer | ✅ |
| Suivi de la batterie, mode économie | À confirmer | ✅ |
| Charge pendant l'utilisation | À confirmer | – |

## Licence

Code sous [GPL-3.0](LICENSE). MicroPython est sous [licence MIT](rp2040/LICENCE-micropython.txt), la police Spleen sous [BSD-2](rp2040/polices/LICENCE). PiKVM est un projet indépendant : ce dépôt n'y est pas affilié.

Tout l'ancien contenu (versions à relais, Portable OS RC1 à RC13.2, essais) est conservé dans la branche [`archive/avant-refonte`](../../tree/archive/avant-refonte).
