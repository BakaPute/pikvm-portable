# Prototype soudé · audit SSH et migration

L’état installé depuis cet audit est décrit dans le [journal d’activation](activation-consultation.md). La consultation est active sur le Pi, avec télémétrie publiée par V3.4. Les essais ci-dessous documentent aussi l’étape antérieure en environnement isolé.

## Point de pause

Prévisualisation locale dans `tests/readonly_preview.py`, réservée à une copie Linux isolée. L’API et les ressources du tableau de bord exigent le cookie natif PiKVM. Elles réutilisent le contrôle de session Portable OS par `GET /auth/check` sur le socket KVMD. Si KVMD est absent ou si l’authentification est désactivée, l’accès est refusé. La prévisualisation écoute sur la boucle locale et ne fournit aucun formulaire de connexion. Sur une copie intégrée de PiKVM, la session doit venir de la connexion native sur la même origine.

La source autorisée est `/run/pikvm-v34/status.sock`. Le consommateur lit un instantané sans envoyer de commande. Le pont APP32 marque la liaison hors ligne après 500 ms. Une réponse hors ligne, incomplète ou illisible et toute valeur hors limites donnent « Indisponible ». Les zéros valides sont conservés. Les champs CPU, mémoire, température et services restent indisponibles faute de source pour cette étape. L’aperçu ne modifie ni nginx ni les routes natives.

Vérification Linux avec `python -m unittest discover -s tests -p test_readonly_preview.py -v`. Les deux sockets des tests sont locaux et temporaires. Leurs réponses sont synthétiques. Le test utilise le vérificateur de session existant et couvre les refus, la perte de fraîcheur signalée par le producteur et l’absence de route de mutation.

Le banc de même origine utilise nginx sous Linux, Python 3.14 et le tag officiel KVMD `v4.213`. Il reprend `kvmd.ctx-server.conf` et les pages natives du tag avec leurs chemins adaptés au dossier de test. La seule location ajoutée est `/extras/portable-readonly/`. Au chargement, les chemins relatifs du CSS, du module JavaScript et de l’API conservent cette origine et ce préfixe. La connexion et la déconnexion utilisent les modules natifs KVMD et un fichier htpasswd temporaire. Les services matériels et les instantanés APP32 sont des fixtures. Le cas périmé est simulé par `online:false`, conformément au contrat du producteur.

Pour reproduire le test HTTP Linux, installer nginx et les dépendances Python `aiohttp aiofiles passlib pyotp`, définir `KVMD_SOURCE` sur un checkout officiel au tag `v4.213`, puis lancer `python -B tests/rc13-native-auth-integration.py`. Ce test utilise la boucle locale et des fichiers temporaires. Il vérifie les pages natives `/`, `/login/` et `/kvm/`, l’authentification HTTP, la route MSD simulée, les refus d’accès, les mesures et la liste des opérations autorisées.

Le job `security-native-auth` exécute aussi le parcours Chromium sur HTTPS avec Python Playwright 1.62.0. Pour le reproduire, ajouter OpenSSL et `libnss3-tools`, installer `playwright==1.62.0`, lancer `python -m playwright install --with-deps chromium` puis définir `PIKVM_TEST_TLS=1` avant la même commande de test. nginx ouvre un port TLS local temporaire. OpenSSL émet un certificat pour `127.0.0.1` et le test importe sa CA dans le profil NSS temporaire de Chromium. La vérification TLS du navigateur reste active. Les certificats et clés sont détruits avec le dossier du banc.

Le test soumet le formulaire natif de connexion, contrôle le chargement des pages et des ressources CSS et JavaScript natives, puis ouvre l’aperçu avec la même session. Il vérifie le refus sans session, la déconnexion et l’expiration serveur d’une session courte. Il vérifie le texte « Indisponible » après chaque instantané manquant, invalide ou marqué périmé, ainsi que l’absence de commandes dans le préfixe de consultation. Ce banc reprend nginx et les fichiers officiels KVMD 4.213 sur le runner Linux. Il simule les services matériels et la télémétrie APP32. La lecture vidéo, la console interactive et une image PiKVM complète restent hors du banc.

Le parcours a réussi avec nginx 1.28.3 et Chromium 151.0.7922.34. Le navigateur a négocié TLS 1.3 avec la CA temporaire. [Journal du test Chromium et KVMD](https://github.com/BakaPute/pikvm-portable/actions/runs/50821852104/job/156846155982)

Branche `codex/rp2040-rev-c`. Dernier code validé `b6f4377ce2f9cf3e65793034affc8c4efb866aab`. Les [workflows #45](https://github.com/BakaPute/pikvm-portable/actions/runs/50780370959) et [#46](https://github.com/BakaPute/pikvm-portable/actions/runs/50780997963) ont réussi leurs six jobs. Sur #46, 402 tests Python par version (3.11 et 3.14), 23 tests Node et essais du pont sur PTY. À la reprise, vérifier la branche, les modifications locales et la tête distante avant toute écriture. Ne pas réinitialiser le dépôt au SHA de référence.

- **Terminé.** Banc V3.4 archivé, audit du Pi et matrice RC13.2, sauvegarde privée, pont C candidat et garde, carte virtuelle et préparateur de cinq lots inactifs (67 fichiers). Une heure de temps simulé, sans validation d’endurance physique.
- **État installé au dernier audit.** PiKVM natif et `pikvm-bouton34.service` seul sur `/dev/ttyAMA0`. MicroPython V3.4 conservé. Aucun pont C ni lot Portable OS déployé. Aucun besoin de contacter l’appareil pour reprendre le développement local.
- **Prochain travail après demande de reprise.** Rejouer le scénario Chromium sur une image PiKVM complète avant de proposer une activation. Suivre ensuite le [plan par lots](deploiement-soude.md). Garder la bascule UART séparée jusqu’à validation de l’exclusion, des verrous de stockage et du retour V3.4. HDMI, USB D+, jauge et ventilateur restent à qualifier.

### Accès SSH existant

Sur le PC d’origine, OpenSSH utilise une clé dédiée dans le profil Windows. Retrouver la cible dans `REPRISE-PRIVEE.txt` sous le dossier privé local `PiKVM-Private` de LocalAppData, ou la demander au propriétaire. Pour un futur diagnostic autorisé, cette commande PowerShell vérifie seulement l’état du service, sans ouvrir l’UART.

```powershell
$cible = Read-Host "Cible SSH utilisateur@hôte confirmée en privé"
ssh -T -i "$HOME\.ssh\pikvm_revc" -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes $cible "systemctl is-active pikvm-bouton34"
```

Le résultat attendu est `active`. Sur un autre PC, vérifier l’empreinte d’hôte par un canal indépendant et faire autoriser une nouvelle clé publique si nécessaire. En cas de changement de clé d’hôte, interrompre la connexion et vérifier son identité. Ne jamais publier la cible, les clés, les archives ou les journaux.

## Historique de la reprise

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
