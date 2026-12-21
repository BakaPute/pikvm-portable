# Pont APP32 V3.4 · candidat hors production

Voir [l'état initial et la migration](prototype-phase3.md). Le service Python sur Pi a utilisé 0,482084 s de CPU en 60,07 s (0,80 % d'un cœur, PID constant), PSS finale 8 366 Kio. Une minute isolée ne donne aucune garantie d'endurance.

## Construction et essai sur Linux de développement

```sh
make -C rp2040/pi pikvm-v34
python3 -u rp2040/tests/v34_pty.py
# Endurance facultative, environ une heure
V34_CYCLES=36000 python3 -u rp2040/tests/v34_pty.py
```

Le test crée son propre PTY et un système de fichiers fictif. Il utilise l'arrêt du script archivé avec sync, vérification plateforme et systemctl remplacés dans le processus de simulation. V34_BENCH rapporte le CPU du pont seul via les ticks de /proc, RSS, PSS et mémoire privée modifiée. À faible charge une mesure courte peut rester sous la résolution du compteur. Comparer ultérieurement sur le même Pi, mêmes clients, mêmes durées, au repos puis KVM actif. Mesurer aussi cgroup, interruptions et pics du processus de garde. Aucune extrapolation de la VM au Pi.

## Contrat et limites

Mesure du [job Linux #45](https://github.com/BakaPute/pikvm-portable/actions/runs/50780370959/job/156704924026) après correction, sur pseudo-terminal GitHub Actions. 120 échanges en 12,04 s, RSS 1 972 Kio, PSS 191 Kio, privé modifié 140 Kio, CPU 0,083 % d’un cœur. L’échantillon CPU correspond à environ un seul tick. Cette mesure exclut le processus de garde et ne démontre aucun gain sur ARM. Le premier refus systemctl est provoqué volontairement pour vérifier CANCEL32, suivi d’un second scénario accepté entièrement simulé.

La carte virtuelle exécute aussi 36 000 réponses sur une heure de temps logique, les transferts complets V3.4 et V3.2 avec contrôle des octets candidats, l’interruption, les rebonds et le retour après absence de Linux sans armement. Cette simulation ne teste ni l’usure flash ni le démarrage physique du candidat. L’endurance en temps réel reste à mesurer.

Le premier essai CI #44 a détecté une substitution trop large de os dans la simulation. La garde de test conserve read et write sur le PTY, neutralise sync et remplace systemctl. Le test exige une requête INFO32 dans les quinze échanges qui suivent le relâchement. Aucun délai artificiel ne valide une transition.

- v34.c réutilise les lectures CPU, mémoire et température de telemetry.c sans interroger le périphérique vidéo. La trame ASCII se termine par un astérisque, deux chiffres hexadécimaux majuscules de somme modulo 256 et LF. Séquence de huit chiffres hexadécimaux initialisée aléatoirement, une transaction en vol. INFO32/STATE32 puis PING34/PONG34 avant PING3X toutes les 100 ms après réponse. IP locale, CPU, dixièmes de degré, RAM utilisée et totale en Mio recalculés toutes les deux secondes, séquence précédente et consigne OLED. PONG3X donne mV, SOC, position signée, clics, bouton, GP11, compteur et durées. -1/-1 indique une jauge indisponible. Le RP gère seul quadrature, rebonds et rendu.
- Échéance de réponse 3 s, nouvelle session après 1 s. Socket Unix status.sock privé dans /run/pikvm-v34 (répertoire root 0700 à provisionner), un instantané JSON par connexion, sans commande. État inconnu après 500 ms. Aucune écriture périodique sur disque. Un verrou propriétaire, flock série, TIOCEXCL et contrôle des services complètent la future exclusion systemd. Le mode --prototype n'est pas installé. Il requiert le programme de garde dans /usr/local/lib/pikvm-v34, le script archivé à son chemin original et /etc/pikvm-v34/luns contenant 1 ou 2 selon le profil qualifié.
- Ne pas utiliser sur le prototype actuel. L'installateur ne bascule aucun service. Un opérateur autorisé devra arrêter le propriétaire précédent et interdire son redémarrage durant la fenêtre. La garde vérifie fuser, services, console et hook, mais un processus privilégié non coopératif reste un risque. Absence de port ou échec du précontrôle impose une relance par superviseur. Pas de mode de commande Web ni de redémarrage dans cette version.
- Démarrage avec relâchement stable 1 s, appui 3 s puis relâchement 500 ms. Annulation à 10 s et oubli du geste en cas de trou supérieur à 500 ms. Le pont attend sans lire pendant que guard34.py hérite du même descripteur. La garde prend les verrous et le marqueur, vérifie les montages, tous les LUN, transferts, bail, maintenance et mises à jour. Puis réutilise verify, status, ARM32/ARMED32 et systemctl du banc, avec CANCEL32 sur exception. Aucun redémarrage déclenché. Les 120 s et le contrôle de fin d'arrêt restent exclusivement au RP. Pas de seconde ouverture UART. En échec de confirmation vérifier le désarmement avant reprise. Un marqueur résiduel après incident bloque la prochaine tentative.
- Limites avant bascule : intégrer tous les producteurs aux verrous, tester la course avec les actions KVMD natives et le reboot, valider la charge de la garde à froid, la perte de l'accusé d'armement, le superviseur et le retour arrière. Les verrous ne protègent pas contre une écriture native extérieure. Toute topologie inconnue doit interdire l'arrêt. Ne jamais simuler GP11 en situation armée.
- Mise à jour SSH conservée via le [programme d'origine](../rp2040/bench/micropython-v34/README.md). En maintenance exclusive, arrêter le pont après autorisation, vérifier le port libre, contrôler la source, préparer APP32 avec bouton et SHA, conserver la version précédente, vérifier le résultat avant toute activation différée autorisée. Une interruption ne justifie aucun reset. Relancer uniquement le propriétaire compatible. Conserver MicroPython jusqu'à validation du [plan de récupération natif](reprise-v34.md).
