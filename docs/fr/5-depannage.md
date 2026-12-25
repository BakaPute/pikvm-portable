# 5. Dépannage

[← Fonctionnement](4-fonctionnement.md) · [Accueil](../../README.md) · [Modules →](6-modules.md) · [English](../en/5-troubleshooting.md)

## Alimentation et écran

| Symptôme | Cause probable | Solution |
|---|---|---|
| Le Pi tourne seulement tant que j'appuie, écran noir | Le RP2040 n'a pas démarré | Garde la molette appuyée, appuie brièvement sur **RESET** (pas BOOT), relâche quand l'écran s'allume. Si ça revient, voir la [jauge](1-materiel.md#la-jauge-à-modifier) |
| Des lignes défilent sur l'écran éteint | Courant de retour par la jauge | Retirer ses deux résistances I²C reliées à la batterie |
| Rien ne s'allume | Batterie vide ou protection déclenchée | Charger, puis mesurer la sortie du chargeur et le 5 V bouton appuyé |
| « Liaison perdue » | Service arrêté ou port série occupé | `journalctl -b -u portable-api`, puis relancer `install.sh` |
| L'arrêt est refusé | Image branchée au PC ou envoi en cours | L'écran indique la raison : éjecter, puis recommencer |
| Linux s'éteint mais rien ne se coupe | GPIO17 ou ligne `gpio-poweroff` manquante | Vérifier la broche 11 et `/boot/config.txt`, relancer `install.sh` |
| Écran lent | Résistances I²C trop faibles | Ajouter R10 et R11 (4,7 kΩ) vers le 3V3 |
| Un cran sur deux, ou deux crans d'un coup | Autre modèle de molette | **Réglages > Écran > Sensibilité** |

## KVM

| Symptôme | Solution |
|---|---|
| « Le PC n'envoie pas d'image » | Vérifier le câble HDMI et la nappe, puis **Réveiller le PC** |
| « USB non relié au PC » | Utiliser le port USB du Pi, pas PWR IN, et un câble de données |
| Clavier ou souris bloqués | **Options > Réparer** |
| Le curseur ne bouge pas dans le BIOS | **Options > Type de souris > Relative**, si proposé |
| Mauvaises lettres dans un texte collé | **Clavier de la machine contrôlée** : Anglais (US) pour un BIOS |
| Souris décalée sur les bords | **Options > Format de l'écran du PC** |
| La clé USB virtuelle n'apparaît pas sur le PC | Attendre quelques secondes, puis la débrancher et la rebrancher. Sinon, **Options > Réparer** |
| Le PC propose de réparer la clé USB virtuelle | Elle a été débranchée sans éjection. Accepter, puis l'éjecter depuis le PC les fois suivantes |
| Image saccadée | **Options > Économe**, ou se rapprocher du Wi-Fi |

## Accéder au Pi

- **Adresse inconnue :** page d'accueil de l'écran, ou son QR code.
- **Aucun réseau :** activer le point d'accès depuis la page Wi-Fi de l'écran.
- **La page web ne répond pas :** l'accueil d'origine de PiKVM reste sur `/index.html` et son KVM sur `/kvm/`.
- **SSH dit « REMOTE HOST IDENTIFICATION HAS CHANGED » :** normal après une réinstallation. Lancer `ssh-keygen -R ADRESSE-DU-PI`.

## Repartir d'une base saine

1. **L'interface web :** relancer `install.sh`. Il remet tous les fichiers en place et garde les réglages.
2. **Le Pi :** [reflasher la carte](2-installation.md), puis lancer `install.sh`. Le RP2040 n'a pas besoin d'être touché.
3. **Le RP2040 :** débrancher la batterie et le Pi, puis [recopier le fichier `.uf2`](2-installation.md#2-préparer-le-rp2040).
4. **Une ancienne version :** chaque état est dans l'[historique Git](../../../../commits/main). Pour installer une version précise :

```
curl -fsSL https://raw.githubusercontent.com/BakaPute/pikvm-portable/main/install.sh | PORTABLE_REF=numero-du-commit bash
```

## Informations utiles pour chercher

```
journalctl -b -u portable-api      # service de l'écran, du Wi-Fi et des ISO
journalctl -b -u kvmd              # clavier, souris, vidéo
vcgencmd get_throttled             # 0x0 = alimentation correcte
```

Relis ces journaux avant de les publier : ils peuvent contenir le nom de tes réseaux.
