# 2. Installation

[← Matériel](1-materiel.md) · [Accueil](../../README.md) · [Utilisation →](3-utilisation.md) · [English](../en/2-installation.md)

Compte environ 30 minutes, dont le premier démarrage de PiKVM.

## 1. Préparer la carte microSD

1. Télécharge l'image **DIY PiKVM V2 pour Raspberry Pi Zero 2 W, HDMI-CSI** depuis la [page officielle de PiKVM](https://docs.pikvm.org/flashing_os/).
2. Écris-la sur la carte avec Raspberry Pi Imager, **sans appliquer de personnalisation**.
3. Ouvre la première partition de la carte. Dans le fichier `pikvm.txt`, ajoute ton Wi-Fi **sans supprimer** la ligne `FIRST_BOOT=1` :

```
FIRST_BOOT=1
WIFI_ESSID='nom-du-reseau'
WIFI_PASSWD='mot-de-passe'
```

Le Pi Zero 2 W ne voit que les réseaux en 2,4 GHz. Autres réglages possibles : [documentation de PiKVM](https://docs.pikvm.org/on_boot_config).

## 2. Préparer le RP2040

À faire une seule fois, sur une carte neuve. Ensuite, les mises à jour passent par la page web.

> [!IMPORTANT]
> **Débranche la batterie et le Pi.** L'USB du RP2040 alimente la même ligne 5 V que le reste. Le plus simple est de le programmer avant de le souder.

1. Télécharge [`pikvm-portable-rp2040.uf2`](../../rp2040/pikvm-portable-rp2040.uf2) (bouton « Download raw file »).
2. Maintiens le bouton **BOOT** du RP2040, branche-le en USB à l'ordinateur, puis relâche. Un lecteur `RPI-RP2` apparaît.
3. Copie le fichier dessus. Le lecteur disparaît, c'est terminé.

Ce fichier contient MicroPython, le chargeur et le programme de l'écran.

## 3. Installer sur le Pi

1. Mets la carte dans le Pi et allume. Le premier démarrage prend plusieurs minutes et le Pi peut redémarrer seul. Tant que l'installation n'est pas faite, l'écran affiche « Démarrage du PiKVM », puis « Liaison perdue ». **N'éteins pas.**
2. Trouve l'adresse du Pi dans l'interface de ta box, puis connecte-toi en SSH (mot de passe d'origine : `root`) :

```
ssh root@ADRESSE-DU-PI
```

3. Lance l'installation :

```
curl -fsSL https://raw.githubusercontent.com/BakaPute/pikvm-portable/main/install.sh | bash
```

Le Pi redémarre tout seul à la fin. L'écran affiche alors l'heure, l'adresse et la batterie.

<details>
<summary>Ce que fait le script</summary>

- Il vérifie que c'est un PiKVM sur Raspberry Pi Zero 2 W, et télécharge ce dépôt.
- Il installe les pages web dans `/usr/share/kvmd/extras/` et le service `portable-api`.
- Il libère le port série du Pi pour le RP2040 et active le signal de fin d'arrêt sur GPIO17. Les fichiers d'origine sont gardés dans `/boot/*.avant-portable`.
- Il remet le système en lecture seule. En cas d'erreur pendant l'installation des pages, l'état précédent est remis.

</details>

## 4. Premiers réglages

1. Ouvre `https://ADRESSE-DU-PI/` (identifiants d'origine : `admin` / `admin`). Le certificat est créé par le Pi, le navigateur affiche donc un avertissement.
2. **Change les mots de passe** : celui du web dans **Réglages > PiKVM**, et celui de root avec `rw`, `passwd`, puis `ro` en SSH.
3. Vérifie l'arrêt : maintiens la molette 3 s et relâche. Tout doit s'éteindre.
4. Facultatif : dans **ISO**, le bouton **Préparer** permet de prêter tout le stockage au PC. **Il efface les images et la clé USB virtuelle déjà présentes.**

Pour essayer le KVM, relie le PC en HDMI et en USB, puis ouvre la page **KVM**.

## Mettre à jour

Dans **Réglages > PiKVM > Mise à jour**, ou sur l'écran dans **Système > Mise à jour**. Le Pi compare sa version à celle de ce dépôt, télécharge la nouvelle et l'installe, programme de l'écran compris. En cas d'échec, l'ancienne version est remise.

Relancer la commande de l'étape 3 fait la même chose à la main. Il faut alors mettre l'écran à jour dans **Réglages > Écran**.

## Sauvegarder les réglages

**Réglages > PiKVM > Sauvegarde des réglages** télécharge un fichier avec les réglages des modules et de l'écran, les raccourcis, le nom du Pi, l'historique de la batterie, et le Wi-Fi si tu donnes un mot de passe au fichier. Il est alors chiffré.

Après une réinstallation, **Choisir un fichier** au même endroit remet ce que tu coches. Les réseaux Wi-Fi déjà connus du Pi ne sont pas touchés. Le mot de passe de la page web, les images ISO et le contenu de la clé USB ne sont pas dans le fichier.

## Tout retirer

```
curl -fsSL https://raw.githubusercontent.com/BakaPute/pikvm-portable/main/install.sh | bash -s retirer
```

PiKVM retrouve son interface d'origine. Les réseaux Wi-Fi, les images et les réglages enregistrés restent. Sans ce programme, la molette ne peut plus éteindre proprement le Pi : arrête-le avec `poweroff`, puis utilise la confirmation sur l'écran pour couper.
