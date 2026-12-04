# Révision C · validation et mesures

## Vérifications logicielles

Sur Windows, le Pico SDK 2.2.0, GNU Arm 14.2.Rel1, CMake 3.31.8, Ninja et Python 3.13 ont compilé les images banc et révision C. La configuration MAX17048 a aussi compilé avec le bus à 100 kHz. Les deux images livrées correspondent à la configuration sans jauge. Voir les [empreintes SHA-256](../rp2040/artifacts/SHA256SUMS).

| Vérification | Exécution |
|---|---|
| CRC, trame maximale, trames coupées ou corrompues, resynchronisation | Test C hôte |
| Impulsions GPIO de démarrage et d’arrêt, maintien du bouton, pertes de signal | Test C hôte, temps et niveaux simulés |
| Bouton, rebonds, appuis multiples et longs, encodeur dans les deux sens et compteurs | Test C hôte |
| Ventilateur, démarrage, hystérésis, perte de température, seuil critique batterie | Test C hôte |
| Écran, récupération I²C simulée, accents, pages, contraste et pourcentage | Test C hôte, framebuffer capturé via un faux SSD1306 |
| Port série et service | Linux x86-64 Alpine sous QEMU, PTY et MCU simulé. Dialogue, erreurs, déduplication, réglages, perte de liaison, reconnexion et rejet d’une ancienne session. |
| Autorisations et réglages Web | Tests Python du profil historique, expiration de la télémétrie, politique d’accès et conflit de réglages |
| Interface Web révision C | Chromium avec Playwright sur la simulation locale Portable OS. Visibilité selon le profil, état du matériel et enregistrement de la luminosité. |
| Non-régression RC13.2 | 388 tests Python exécutés sur Windows après l’intégration des schémas (19 ignorés). Les deux tests C hôte ont été recompilés et exécutés. La validation précédente a également exécuté 23 tests Node. |
| Compatibilité binaire du pont | Compilation Linux ARM 32 bits hard-float et Linux x86-64. |

Reproduire les tests C sur un hôte Linux avec un compilateur C. Sur Windows, Zig avec `zig cc -target x86_64-windows-gnu` peut remplacer `cc` pour les deux premiers exécutables. Le dernier test C demande Linux et un PTY.

```sh
cc -std=c11 -Wall -Wextra -Werror -I rp2040/common rp2040/tests/core.c rp2040/common/wire.c rp2040/common/control.c -o /tmp/pikvm-rp2040-core
/tmp/pikvm-rp2040-core
cc -std=c11 -Wall -Wextra -Werror -I rp2040/common -I rp2040/firmware rp2040/tests/oled.c rp2040/firmware/screen.c rp2040/common/wire.c rp2040/common/control.c -o /tmp/pikvm-rp2040-oled
/tmp/pikvm-rp2040-oled
make -C rp2040/pi
cc -D_GNU_SOURCE -std=c11 -Wall -Wextra -Werror -I rp2040/common rp2040/tests/linux_bridge.c rp2040/common/wire.c rp2040/common/control.c -o /tmp/pikvm-rp2040-pty
/tmp/pikvm-rp2040-pty "$PWD/rp2040/pi/pikvm-rp2040"
python -m pip install Pillow aiohttp
python -m unittest discover -s tests -v
node --test tests/portable-ui.test.mjs
```

Le simulateur utilise l’option `--simulate` du pont, un port PTY local et un répertoire temporaire. Cette option enregistre les transitions au journal de simulation sans appeler systemd.

Pour le test navigateur, utiliser les dépendances Playwright de la [CI existante](../.github/workflows/pikvm-share.yml) et lancer `python tests/portable_preview.py --port 8765`. Dans un deuxième terminal, exécuter `node rp2040/tests/web.cjs`. Définir `PORTABLE_BROWSER_PATH` pour utiliser un Chromium installé localement.

## CI GitHub et historique

Le [workflow PIKVM-SHARE checks](https://github.com/BakaPute/pikvm-portable/actions/workflows/pikvm-share.yml) conserve les jobs historiques d’intégration navigateur, SSH, authentification KVMD et validation SHARE. Les quatre actions officielles sont épinglées à des versions à runtime Node.js 24. Le Node.js 22 installé par setup-node continue de servir aux scripts JavaScript du projet.

Le job RP2040 compile `portable-bench` et `portable-rev-c` avec Pico SDK 2.2.0 et la jauge désactivée. Il exécute les tests C du cœur et de l’OLED, les échanges UART avec le pont Linux sur un PTY et les contrôles du faisceau. Les SHA-256 des UF2 versionnés sont vérifiés dans leur répertoire. Les deux UF2 construits par le runner sont archivés avec leur propre manifeste, car le compilateur du runner peut produire des binaires différents des builds Windows. Le job navigateur couvre aussi le panneau de configuration révision C.

| Runs historiques | Constat et vérification actuelle |
|---|---|
| [#38](https://github.com/BakaPute/pikvm-portable/actions/runs/47303624132) et [#39](https://github.com/BakaPute/pikvm-portable/actions/runs/47307802611) | Le #38 annonce la réussite du test OLED puis échoue dans `route.fulfill` lors de la fin de vie des requêtes. Le même fichier passe au #39. Le serveur de simulation local retarde désormais lui-même une vraie réponse HTTP. Le test vérifie l’enchaînement des brouillons et recharge puis ferme la page pendant une requête bloquée. |
| [#30](https://github.com/BakaPute/pikvm-portable/actions/runs/42028647063) et [#26](https://github.com/BakaPute/pikvm-portable/actions/runs/42001118139) | `route.fetch` après fermeture dans le test OLED et `route.fulfill` dans le test navigateur général. Les états OLED de ce dernier sont maintenant fournis par la fixture HTTP, avec les mêmes vérifications fonctionnelles. |
| [#31](https://github.com/BakaPute/pikvm-portable/actions/runs/42034397985) et [#32](https://github.com/BakaPute/pikvm-portable/actions/runs/42034630776) | Refus de connexion de la fixture navigateur au démarrage et diagnostic sudo non concluant dans l’ancien test SSH. La CI attend une réponse HTTP au lieu d’un délai fixe. Les contrôles SSH restent actifs. |
| [#29](https://github.com/BakaPute/pikvm-portable/actions/runs/42018292099), [#26](https://github.com/BakaPute/pikvm-portable/actions/runs/42001118139), [#20](https://github.com/BakaPute/pikvm-portable/actions/runs/41856374303) et [#18](https://github.com/BakaPute/pikvm-portable/actions/runs/41824282735) | Anciens problèmes de répertoires de test, de fichiers SSH système, de restauration des préférences ou d’aperçu. Les scénarios restent exécutés par la suite actuelle. |
| [#22](https://github.com/BakaPute/pikvm-portable/actions/runs/41857724924), [#21](https://github.com/BakaPute/pikvm-portable/actions/runs/41856787587) et [#13](https://github.com/BakaPute/pikvm-portable/actions/runs/41605012283) | Anciens délais de synchronisation des pixels et vérifications asynchrones du relâchement KVM. Le test OLED compare toujours les pixels et le navigateur général vérifie toujours la libération de la capture. |

## Vérification documentaire du faisceau

Les fichiers PDF, les deux vues de la netlist, la polarité des diodes, les protections d’alimentation et la concordance GPIO sont contrôlés par `python -m unittest discover -s tests -p test_rp2040_hardware_docs.py -v`. Le [plan de validation matérielle](materiel/revision-c/validation.md) précise les mesures à relever sur banc.

## Banc électrique à réaliser

| Essai | Observation attendue |
|---|---|
| Démarrage avec appui, appui prolongé et relâchement | GP2 passe à HIGH avant l’initialisation des périphériques. L’appui initial ne déclenche aucun menu. |
| Arrêt et redémarrage Linux | Capturer GPIO17, GP9, GP2 et 5 V par oscilloscope. La séquence complète d’arrêt est le seul cas qui autorise la coupure. |
| Bouton maintenu pendant l’arrêt | GP2 reste actif pendant l’appui. Après relâchement stable, la coupure n’est possible que si le HIGH final est encore présent. |
| Pi absent, UART débranchée ou GPIO bloqué | L’écran indique l’état disponible, la ventilation devient maximale et GP2 reste actif. |
| Firmware banc, jauge et OLED | Mesurer tensions de repos et fronts d’I²C à 100 kHz avant l’essai à 400 kHz. Vérifier sens de l’encodeur, rebonds, écran et accents sur les composants physiques. |
| Jauge basse et récupération | Simuler une batterie basse, vérifier les refus si un LUN reste monté puis l’arrêt lorsque les verrous et lecteurs sont libérés. Vérifier les coupures BMS et l’absence de réalimentation. |
| Ventilateur réel | Mesurer disponibilité du 5 V, démarrage, régime minimal, échauffement de Q4 et bruit avec les quatre modes. |
| USB-C, HDMI et chargeur | Vérifier les retours VBUS et I²C hors tension puis la recharge en fonctionnement. Contrôler la vidéo, le clavier et la souris sur carte laboratoire avec les deux lecteurs. |
| Retour historique | Démarrer le circuit et la microSD historiques, vérifier OLED, bouton, Wi-Fi, SHARE et contenus des deux LUN. |

## Consommation

Médianes historiques observées sous RC13.1 sur le Pi, avec l’interface Web ouverte et sans source HDMI. [Mesures versionnées](performance/rc132-pi-readonly.json)

| Processus | PSS | CPU sur un cœur |
|---|---:|---:|
| `pikvm-oled-custom` | 12 825 Kio | 7,49 % |
| `pikvm-button-menu` | 9 098 Kio | 9,06 % |
| `pikvm-portable-api` | 31 294 Kio | 1,27 % |
| `pikvm-share-api` | 9 850 Kio | 0 % |
| `wifi-wizard-api` | 9 604 Kio | 0 % |
| Nouveau pont C en VM x86-64, un relevé `smaps_rollup` avec PTY actif | 105 Kio | — |

Le relevé VM confirme l’ordre de grandeur dans la simulation. Les deux processus historiques déplacés représentent ensemble 21 923 Kio PSS dans la mesure RC13.1. Le gain net et le CPU du pont doivent être mesurés sur le même Pi, avec les mêmes services, après le basculement. Utiliser `scripts/pikvm-portable-perf` et compléter avec `/proc/<pid>/smaps_rollup` et les compteurs cgroup du pont. Comparer repos, interface Web ouverte puis KVM avec HDMI, en conservant la même durée et fréquence d’échantillonnage, et relever aussi `MemAvailable`.
