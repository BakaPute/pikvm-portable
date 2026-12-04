# Portable OS · migration RP2040 révision C

## Architecture

La branche locale `codex/rp2040-rev-c` part de `005e2709dbf9c94c4f841272f3ff834fa5617d81` (RC13.2). Les mesures versionnées de novembre ont été prises sous RC13.1. La version installée connue indiquée pour ce projet est RC13.2. L’état réel de l’appareil n’a pas été interrogé.

| Composant | Profil historique | Profil révision C |
|---|---|---|
| `pikvm-power-hold` et `pikvm-power-cut` | GPIO17 maintient le relais et le hook abaisse la ligne pour un arrêt demandé | GP2 maintient les MOSFET. Le noyau possède seul GPIO17. |
| `pikvm-oled-custom`, `pikvm_oled_ui`, `pikvm_oled_nav` | Python/Pillow, SSD1306 I²C, rendu et miroir Web sur le Pi | Pages natives du RP2040, police embarquée et SSD1306 sur I²C1. Le panneau Web lit un état structuré. |
| `pikvm-button-menu`, `pikvm_gestures`, `pikvm_gpio` | Bouton GPIO18, menus et actions Linux | Encodeur et bouton sur RP2040. Actions physiques d’arrêt et de redémarrage relayées au service Linux. |
| `pikvm-portable-api` et Web | Authentification PiKVM et réglages RC13.2 | Même chemin authentifié, avec un panneau révision C dans les paramètres matériels. |
| KVMD, vidéo, gadget USB, deux LUN, PIKVM-SHARE, ISO, Wi-Fi, SSH | Services natifs | Services natifs. Le pont consulte leurs états et utilise les verrous existants avant une action physique d’alimentation. |
| Batterie et ventilateur | Jauge sur le Pi. Aucun service historique dédié au ventilateur repéré. | Jauge et PWM du RP2040. |

Le panneau matériel affiche liaison, firmware, batterie, PWM, écran, compteurs et diagnostics UART. Il synchronise mode, courbe, contraste, profil et seuils batterie. La lecture exige `system.diagnostics`. La modification exige `system.settings`, `oled.pages` et `oled.notifications`. En révision C, l’API de batterie historique alimente aussi le tableau de bord depuis la télémétrie du RP2040.

L’OLED reproduit le démarrage avec logo, l’attente UART, la liaison perdue, l’accueil, le réseau, le Wi-Fi, le CPU/RAM/température/uptime, la batterie, les deux LUN, noms d’ISO et HDMI. Les pages sont rendues localement avec accents français et deux profils. Tourner fait défiler pages ou choix. Un appui sélectionne, deux ouvrent ou ferment le menu, trois reviennent à l’accueil. Les doubles appuis dans les menus OLED et ventilation basculent le profil ou permettent d’éditer le PWM manuel. Un maintien ouvre le menu Alimentation. Un second maintien valide. L’appui d’allumage est neutralisé jusqu’au relâchement stable.

Le miroir OLED révision C, les sous-menus QR, Wi-Fi/hotspot, le navigateur de dossiers ISO avec connexion/éjection et le suivi visuel des transferts restent à porter. Les fonctions correspondantes restent accessibles via les interfaces Web natives.

## Câblage et arrêt

Voir le [dossier matériel de référence révision C](materiel/revision-c/README.md) pour les PDF originaux, la BOM et la netlist. Le [schéma fonctionnel](rp2040-schema-rev-c.md) reste une vue d’ensemble.

| RP2040 | Utilisation |
|---|---|
| GP0 / GP1 | UART0 TX vers Pi GPIO15 (broche 10) / RX depuis Pi GPIO14 (broche 8), 1 kΩ sur chaque ligne |
| GP2 | POWER_HOLD, HIGH actif |
| GP3 / GP4 | Encodeur A / B, pull-up interne |
| GP5 | Bouton, pull-up interne, HIGH appuyé avec Q3 |
| GP6 / GP7 | I²C1 SDA / SCL, pull-up externes adaptés sur rail commuté 3,3 V |
| GP8 | PWM matériel du ventilateur, Q4 |
| GP9 | PI_LIVE depuis Pi GPIO17 (broche 11) via 1 kΩ, pull-down interne |

Alimentation depuis le step-up 5 V, retour commun protégé par le BMS. Le GND Pi est disponible broche 6, le 5 V broche 2 ou 4. Les rails 3,3 V restent isolés l’un de l’autre. OLED alimenté par le 3,3 V du RP2040 à l’adresse `0x3c`. MAX17048 optionnel à `0x36`, alimenté par la batterie protégée après validation du breakout.

Le firmware place le registre GP2 à HIGH avant d’activer le mode sortie et initialise ensuite les autres périphériques. Le firmware banc laisse GP2 en entrée. En révision C, `gpio-poweroff` maintient GPIO17 inactif pendant l’exploitation puis émet HIGH 100 ms, LOW 100 ms, HIGH à l’étape finale de `poweroff`. Le firmware exige d’abord 250 ms de LOW, des impulsions de 75 à 145 ms, puis 160 ms de HIGH final continu. Le bouton doit être relâché de façon stable et le signal final encore présent. Un LOW pendant l’attente annule la confirmation. Un redémarrage Linux n’emploie pas ce callback. [Pilote noyau Raspberry Pi](https://raw.githubusercontent.com/raspberrypi/linux/rpi-6.12.y/drivers/power/reset/gpio-poweroff.c) · [Overlay Raspberry Pi](https://raw.githubusercontent.com/raspberrypi/linux/rpi-6.12.y/arch/arm/boot/dts/overlays/gpio-poweroff-overlay.dts)

Le pont observe les deux LUN et la réservation SHARE. Il prend les verrous de transfert et de stockage avant de demander une transition à systemd. Il refuse si les deux LUN ne sont pas explicitement vides. Les opérations KVMD natives et celles d’autres processus peuvent évoluer en dehors de ces verrous. Linux conserve l’arrêt des services et le démontage.

## Compilation

Prérequis firmware. Git, CMake ≥ 3.20, Ninja, GNU Arm Embedded et Python 3. Cible SDK `waveshare_rp2040_zero`. Pillow sert uniquement à régénérer la police embarquée via `rp2040/firmware/font.py`.

```powershell
# Windows, outils dans le PATH
git clone --branch 2.2.0 --depth 1 https://github.com/raspberrypi/pico-sdk.git C:/dev/pico-sdk
$env:PICO_SDK_PATH = 'C:/dev/pico-sdk'
cmake -S rp2040/firmware -B build-rp2040 -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build-rp2040
```

```sh
# Linux
git clone --branch 2.2.0 --depth 1 https://github.com/raspberrypi/pico-sdk.git ../pico-sdk
export PICO_SDK_PATH="$(realpath ../pico-sdk)"
cmake -S rp2040/firmware -B build-rp2040 -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build-rp2040
make -C rp2040/pi
```

Images compilées [firmware de banc](../rp2040/artifacts/portable-bench.uf2) et [firmware révision C](../rp2040/artifacts/portable-rev-c.uf2). La jauge est désactivée par défaut. Après identification et validation du MAX17048, ajouter `-DPORTABLE_MAX17048=ON` à la configuration. I²C est réglé à 100 kHz. Une fois les fronts validés avec les deux modules, tester `-DPORTABLE_I2C_HZ=400000`. Le PWM d’alimentation démarre à 250 Hz, valeur de banc à confirmer avec le ventilateur. Son paramètre est `-DPORTABLE_FAN_HZ=250`. Sans température récente ou si la température atteint le haut de la courbe, le ventilateur passe à 100 %. Il reçoit une impulsion pleine vitesse au démarrage depuis l’arrêt.

## Installation de laboratoire et migration

1. Utiliser une carte microSD de laboratoire dédiée et garder la carte historique intacte. Sauvegarder `config.txt`, `cmdline.txt`, les états des unités et le hook d’arrêt. Avec le RP2040 alimenté séparément, copier d’abord `portable-bench.uf2` via BOOTSEL. GP2 reste en entrée. Tester écran, bouton et encodeur. Utiliser un adaptateur UART 3,3 V.
2. Sur la carte de laboratoire, installer les fichiers Portable OS de cette branche avec la procédure additive RC13.2 et ses sauvegardes **avant** de sélectionner le profil révision C. Le bootstrap matériel historique refuse un profil révision C actif. Les anciennes commandes de maintenance OLED peuvent essayer de redémarrer les unités historiques. Préparer explicitement toute future mise à jour révision C.
3. Sur la carte de laboratoire, arrêter et désactiver `pikvm-power-hold.service`, `pikvm-oled-custom.service` et `pikvm-button-menu.service`. Déplacer leurs fichiers d’unité, installés historiquement sous `/etc/systemd/system/`, vers la sauvegarde, puis masquer les trois unités durablement avec `systemctl mask`. Déplacer `/usr/lib/systemd/system-shutdown/pikvm-power-cut` vers la sauvegarde. Recenser toute autre écriture de GPIO17 avant le basculement.
4. Appliquer le fragment `rp2040/pi/config.txt.example` dans le fichier de boot réellement utilisé (`/boot/config.txt` ou `/boot/firmware/config.txt`). Vérifier que l’overlay du noyau supporte les délais nommés. Le profil de référence réserve le PL011 à GPIO14/15 avec `disable-bt`. Retirer la console série du `cmdline.txt` et désactiver le getty série ainsi que `hciuart` s’il existe. La console USB gadget reste configurée séparément. [Configuration UART Raspberry Pi](https://www.raspberrypi.com/documentation/computers/configuration.html#configuring-uarts)
5. Installer les fichiers ci-dessous sur le Pi de laboratoire, avec le système de fichiers racine rendu temporairement accessible en écriture selon la procédure PiKVM, puis le remonter dans son mode habituel.

```sh
install -Dm755 rp2040/pi/pikvm-rp2040 /usr/local/bin/pikvm-rp2040
install -Dm755 rp2040/pi/check-rp2040-profile /usr/local/lib/pikvm-portable/check-rp2040-profile
install -Dm644 systemd/pikvm-rp2040.service /etc/systemd/system/pikvm-rp2040.service
install -d -m755 /etc/pikvm-rp2040
touch /etc/pikvm-rp2040/revision-c
systemctl daemon-reload
systemctl enable pikvm-rp2040.service
```

6. Faire les captures de GPIO17, GP9 et GP2 sur alimentation séparée, avec le firmware banc et sans circuit de maintien. Vérifier `readlink -f /dev/serial0`, `systemctl status pikvm-rp2040` et `journalctl -u pikvm-rp2040`. L’unité exige un pilote gpio-poweroff lié et les services historiques masqués. Ensuite valider le montage sur une charge de laboratoire, puis avec la carte SD de laboratoire et le firmware révision C. Contrôler que le 5 V disparaît après arrêt et reste présent après redémarrage.

## Retour arrière

Éteindre le montage de laboratoire, débrancher les alimentations et restaurer le circuit historique avant d’utiliser à nouveau une configuration où GPIO17 sert de maintien. Le retour le plus direct consiste à réinsérer la microSD historique. Pour restaurer la carte de laboratoire, désactiver et arrêter `pikvm-rp2040`, retirer le marqueur révision C, restaurer les fichiers de boot et le hook d’arrêt, démasquer les anciennes unités, restaurer leurs fichiers, puis recharger systemd et rétablir les états consignés avant migration. Restaurer les fichiers Portable OS via le journal de rollback RC13.2 si nécessaire. Au premier démarrage, vérifier le rôle du GPIO17, l’OLED historique et le bouton sur le matériel correspondant.

## Limites matérielles

- Un reset, le mode BOOTSEL ou une chute de tension du RP2040 peut relâcher immédiatement GP2 et couper le Pi. Le firmware n’active pas de mécanisme de reset automatique. La durée d’appui minimale au démarrage dépend du step-up et doit être mesurée.
- Confirmer les références et l’implantation du BMS, chargeur, step-up, MOSFET, jauge et ventilateur. Mesurer courant d’appel, partage de courant et température des AO3401, rails, tenue sous charge et seuil bas. Valider séparément recharge et utilisation simultanées par l’unique USB-C, retours de courant par VBUS et comportement de la masse commune protégée.
- La jauge reste alimentée à l’arrêt. Mesurer SDA/SCL et les rails quand le RP2040 est hors tension, avec et sans USB/HDMI. Vérifier les pull-up du breakout et toute réalimentation via UART ou PI_LIVE. Le MAX17048 renvoie tension et pourcentage. Une durée restante crédible et le courant demeurent indisponibles avec les données actuelles. [Documentation Analog Devices MAX17048](https://www.analog.com/en/products/max17048.html)
- Le PWM indiqué est un rapport cyclique. Le ventilateur deux fils ne donne aucune vitesse mesurée. Tester le démarrage et le bruit aux limites de la courbe. L’arrêt batterie critique exige un état critique pendant dix secondes, une liaison valide et des lecteurs disponibles pour l’arrêt. Face à un refus ou à une liaison perdue, le BMS reste la protection matérielle de la cellule.
- La confirmation GPIO dépend du comportement du noyau installé et du câblage. Si l’utilisateur maintient le bouton au-delà du HIGH final et que la ligne retombe, l’alimentation reste maintenue. Mesurer aussi la broche lors du reboot, du démarrage, d’un crash et de la perte de communication.

Voir le [protocole UART](rp2040-protocole.md) et les [tests et mesures](rp2040-tests.md).
