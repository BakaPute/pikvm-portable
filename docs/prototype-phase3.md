# Prototype soudé · audit SSH et migration

Suite de l’audit [6fec405](https://github.com/BakaPute/pikvm-portable/commit/6fec405) — [pont V3.4 et essais](pont-v34.md) puis [préparation modulaire](deploiement-soude.md). Les sources du pont et le préparateur sont disponibles, aucun lot installé. Prochaine étape recommandée sur copie Linux, intégrer les dépendances de l’API en lecture seule et vérifier le routage de secours avant tout essai sur appareil. Conserver le service bouton34 pendant cette étape.

Complément au [tableau fonctionnel RC13.2](reprise-v34.md) et au [banc de secours](../rp2040/bench/micropython-v34/README.md). Inventaire passif du 21 décembre 2026. La seule modification persistante est l'ajout d'une clé publique dédiée avec restriction des redirections et sans terminal interactif. Identité vérifiée via known_hosts, contrôle strict maintenu. Aucune intervention RP2040.

## Mesures sur le Pi

Arch Linux ARM armv7l, noyau 6.12.105-1-rpi, KVMD et plateforme v2-hdmi-zero2w 4.213-1, Python 3.14.7, Pillow 12.3, aiohttp 3.13.5, GCC 16.1.1, make, v4l-utils, OpenSSH, hostapd et dnsmasq présents. Wi-Fi connecté en 2,4 GHz. Aucun service en échec. Les erreurs relevées concernent surtout les écritures de démarrage et lastlog sur système ro. Aucun avertissement du service bouton dans le journal du démarrage. L'heure de démarrage antérieure à la synchronisation rend les dates de journaux peu fiables pour mesurer les durées.

Racine ext4, boot vfat, PST et MSD ext4 distincts. Racine, boot et MSD en lecture seule. Disponibles environ 3,1 Gio, 207 Mio et 228 Gio respectivement. 389 Mio de RAM, 176 disponibles, sans swap. Température ponctuelle 38,6 °C, throttled=0x0. Service bouton actif et activé, zéro redémarrage, RSS 18 576 Kio, PSS 8 362 Kio, privé modifié 7 036 Kio. Script et unité identiques octet pour octet au fichier archivé et à son unité intégrée. Dernier état journalisé GP11 bas, bouton relâché, HOLD haut, désarmé, SHA disponible, application 2. Pas de lecture directe de la flash.

GPIO14/15 TXD0/RXD0, GPIO17 sortie basse, gpio-poweroff 100/100/10000, UART activé, Bluetooth désactivé, console tty1 seule, getty série masqué. Le seul propriétaire de ttyAMA0 est bouton34. Aucun serial0. Le code confirme GP2 puis GP3/4, GP5 actif haut, GP6/7 SoftI2C 50000 Hz timeout 5000 µs, GP11/12/13 et GP16. GP8 non piloté. L'écran essaie 0x3C puis 0x3D. La jauge 0x36 reste en lecture seule. La position est moins le cumul des transitions divisé par quatre aux crans complets.

## Matrice de décision

| Catégorie | Fonctions et état | Condition de passage |
|---|---|---|
| Présentes | KVMD, nginx, OTG, Wi-Fi, SSH, capture TC358743 déclarée, Drive 0 vide, bouton34 | Garder les accès natifs et les profils actuels |
| À réinstaller | Tableau de bord, console personnalisée, diagnostics, préférences, comptes, rôles, audit, portail, assistant Wi-Fi et hotspot, Image Manager, ISO, transferts et SHARE | Lots indépendants, droits et restauration vérifiés par lot |
| À adapter | API, stockage, verrouillage, mises à jour, commandes Web et SSH, batterie et alertes, gestion d'inactivité | Profil à un LUN aujourd'hui. Deux seulement après ajout explicite du second et de son image. fsck.exfat absent. Aucun formatage |
| Sur RP2040 | GP2, GP11, détection des crans, clics et relâchement, OLED diagnostic, jauge, réception APP32 | Conserver MicroPython. La décision d'appui long reste côté Linux |
| Incompatibles | UF2 historiques, protocole C v1, installateurs globaux, arrêt direct, auto-shutdown et pilotage Linux GPIO17 | Interdire leur activation sur cette carte |
| Retirables du paquet soudé | power-hold, hook power-cut, button-menu, oled-custom et son drop-in, ancien lecteur batterie I²C Linux | Garder les sources pour les profils historiques. Aucun de ces services personnalisés à désinstaller sur l'image observée |
| À développer | Pont V3.4, coordinateur, miroir, QR, pages et sous-menus, réglages, progression, transfert des actions et notifications, ventilation future | Reprendre les références visuelles RC12.1, validation des actions côté Linux, capacité annoncée par le matériel |
| Validation physique | D+, HID, MSD, vidéo, ventilateur absent, référence jauge, flash, charge et endurance | UDC non attaché malgré trois HID configurés. Requête V4L2 sans liaison. Vérifier nappe hors tension et source connue, puis énumération sur un hôte. Aucun diagnostic définitif sur les soudures |

## Sauvegarde privée et récupération

Inventaire, paquets, réseau, unités et journaux conservés localement sous ACL utilisateur hors dépôt. recovery.tar contient /etc, /boot, le script V3.4 et la sauvegarde initiale. pst.tar contient le stockage persistant. Manifeste SHA256SUMS vérifié. Les fichiers de démarrage, override KVMD, script et unité ont aussi été comparés à la source distante. Les archives peuvent contenir des secrets. Elles ne couvrent pas les images MSD, toute la carte ou la flash MCU.

Pour une reprise, vérifier les sommes et lister les archives en privé. Sur copie hors ligne de même version monter les partitions aux emplacements corrects, sauvegarder les destinations et restaurer sélectivement les fichiers nécessaires en conservant modes, propriétaires et liens. Ne pas écraser en bloc les identités SSH ou les paramètres réseau. Comparer les empreintes, vérifier l'unité, le masque getty et les overlays. Pour une réparation en ligne autorisée, sauvegarder avant rw, contrôler, sync, ro et vérifier les montages y compris en erreur. Tester la restauration sur copie avant toute bascule. Les archives n'ont pas été réappliquées.
