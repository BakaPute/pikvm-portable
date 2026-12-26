# 4. Fonctionnement

[← Utilisation](3-utilisation.md) · [Accueil](../../README.md) · [Dépannage →](5-depannage.md) · [English](../en/4-how-it-works.md)

## Vue d'ensemble

```mermaid
flowchart TB
  subgraph Navigateur
    W[Pages web]
  end
  subgraph Pi[Pi Zero 2 W, PiKVM]
    N[nginx + connexion PiKVM]
    K[kvmd : clavier, souris, vidéo, images]
    A[portable-api : écran, Wi-Fi, ISO, réglages]
  end
  subgraph RP[RP2040-Zero]
    R[MicroPython : écran, molette, voyant, maintien]
  end
  W <--> N
  N <--> K
  N <--> A
  A <--> K
  A <-->|série 115200 bauds| R
```

PiKVM n'est pas modifié. Tout s'ajoute par ses emplacements d'extension (`/usr/share/kvmd/extras/`), un service et un thème.

## L'alimentation

| Étape | Ce qui se passe |
|---|---|
| Appui | BTN passe à 0 V, D1 tire GATE_PWR, les AO3401 conduisent |
| Démarrage | `main.py` met GP2 à l'état haut dès sa première ligne, Q2 prend le relais |
| Demande d'arrêt | Le Pi vérifie les disques et l'image branchée, éjecte si besoin, envoie `ARM32`, puis `poweroff` |
| Fin de Linux | Le noyau (`gpio-poweroff`) envoie sur GPIO17 : 100 ms haut, 100 ms bas, puis haut |
| Coupure | Le RP2040 met GP2 à 0 seulement s'il a été armé depuis moins de 120 s, si la séquence est complète et si le bouton est relâché |

Une panne ou un délai dépassé ne coupe jamais le courant. Seule exception volontaire : si le Pi ne répond plus, un appui de 3 s propose de couper après confirmation à l'écran.

**Règle à retenir : ne réinitialise pas le RP2040 pendant que le Pi tourne**, sauf bouton maintenu. GP2 retomberait et tout s'éteindrait d'un coup.

## Le programme du RP2040

| Fichier | Rôle |
|---|---|
| `rp2040/main.py` | Chargeur : prend l'alimentation, choisit l'application, contient un affichage de secours (V3.2) |
| `rp2040/ecran_rp2040.py` | Application : écran, menus, molette, voyant, liaison série |
| `rp2040/construire.py` | Ajoute les polices, réduit l'application sous 32 Ko et vérifie que le programme réduit est identique aux noms près |
| `rp2040/faire_uf2.py` | Produit le fichier `.uf2` |

L'application reçue par la liaison série est vérifiée par SHA-256 puis essayée. Elle devient définitive après 15 s de liaison et d'écran corrects. Sinon, la précédente revient à un démarrage suivant.

Le RP2040 dessine tout lui-même, ce qui rend la molette immédiate. Le Pi envoie seulement des données : pages, menus, valeurs. Il ne connaît aucun module en particulier.

### La liaison série

Une trame : `0x01`, contenu, 8 caractères de contrôle, fin de ligne. Les messages importants portent un numéro et sont renvoyés tant qu'ils ne sont pas confirmés.

| Du Pi vers le RP2040 | | Du RP2040 vers le Pi | |
|---|---|---|---|
| `H` | Réglages | `N` | Bonjour, version |
| `S` | Heure, Wi-Fi, prise USB | `b` | Batterie |
| `C` / `c` | Ordre / contenu des pages | `o` | Ouvrir un menu |
| `M` / `X` | Menu / à oublier | `a` / `e` | Action / valeur en cours |
| `Q`, `V`, `T`, `B` | QR, texte, message, attente | `P` | Demande d'arrêt |
| `W` | Couleur du voyant | `m` | Copie de l'écran |

S'y ajoutent les commandes d'origine en texte : `ARM32`, `CANCEL32`, `BEGIN32`, `DATA32`, `END32`, `RELOAD32`.

## Le service du Pi

`portable-api.service` lance `pi/api.py` et répond sur `/run/portable/api.sock`, derrière la connexion PiKVM.

| Fichier | Rôle |
|---|---|
| `api.py` | Réglages, Wi-Fi, point d'accès, raccourcis KVM |
| `fichiers.py` | Listes, rangement et envois avec reprise, communs aux images et à la clé |
| `iso.py`, `exfat.py` | Images, téléchargement par lien, prêt du stockage |
| `cle.py` | Clé USB virtuelle |
| `ecran.py`, `ecran_pages.py` | Liaison avec le RP2040, arrêt, pages de l'écran |
| `maj.py` | Mise à jour depuis ce dépôt, dans un service à part |
| `suivi.py` | Suivi de la batterie, alertes et mode économie |
| `sauvegarde.py` | Sauvegarde chiffrée et remise des réglages |
| `voyant.py` | Couleurs du voyant, script de l'utilisateur isolé sans droits |
| `modules/` | Pages web KVM, ISO, Clé USB, Batterie, Wi-Fi, Réglages |
| `web/` | Menu, accueil, composants communs |

Le stockage appartient soit au Pi, soit au PC, jamais aux deux à la fois : partager un disque monté des deux côtés l'abîmerait.

La clé USB virtuelle est un fichier de taille fixe (`.cle/cle.img`) dans ce stockage, présenté par le second lecteur USB de PiKVM (`otg.devices.drives`). Débranchée, le Pi la monte juste le temps d'une opération. Branchée, le PC seul y écrit : le Pi la relit en lecture seule, avec un montage neuf, une fois que le PC n'écrit plus depuis deux secondes.

## Où sont les données

| Chemin | Contenu |
|---|---|
| `/etc/kvmd/portable.json` | Réglages, raccourcis, mots de passe Wi-Fi pour les QR (root seulement) |
| `/etc/kvmd/portable-batterie.json` | Historique de la batterie, écrit toutes les 30 minutes et avant l'arrêt |
| `/etc/wpa_supplicant/wpa_supplicant-wlan0.conf` | Réseaux Wi-Fi |
| `/var/lib/kvmd/msd` | Images ISO et clé USB virtuelle |
| `/etc/kvmd/override.d/0101-portable-cle.yaml` | Activation du second lecteur USB, écrite à la création de la clé |
| `/boot/config.txt`, `/boot/cmdline.txt` | Port série et GPIO17. Originaux : `*.avant-portable` |

## Économie de ressources

Le service ne fait rien quand rien ne change. Il dort jusqu'au prochain message du RP2040, à la prochaine échéance ou à un geste. Quand l'écran est éteint, ses pages ne sont plus préparées. Les réglages restent en mémoire et ne sont relus que si leur fichier change. Le navigateur garde les pages web et ne les recharge qu'après une mise à jour. La page KVM met la vidéo en pause après 30 minutes sans activité.

La carte est en lecture seule. Le service passe en écriture juste le temps d'enregistrer, ce qui la protège des coupures.

## Développer

```
pip install littlefs-python==0.19.2 pyflakes pyyaml
bash tests/verifier.sh                  # tout ce que vérifie GitHub
python3 rp2040/faire_uf2.py             # après un changement du RP2040
cd tests/emulateur && npm install && python3 essai.py
```

L'émulateur exécute le vrai MicroPython avec un écran, une jauge et une molette simulés.
