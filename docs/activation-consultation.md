# Consultation Portable OS sur le prototype soudé

## Application historique restaurée

L’adresse racine du prototype redirige désormais vers `/extras/portable-os/`. Il s’agit du HTML, des modules JavaScript, des feuilles CSS et des assets de l’application RC13.2 issue de `005e270`. L’accueil natif reste disponible via `/legacy/` et `/index.html`, et la console native via `/kvm/`. La session KVMD protège les deux interfaces.

Les services `pikvm-portable-original` et `portable-soldered-tools` tournent sur le Pi. Le premier sert les diagnostics et les préférences historiques. Le second fournit les routes des dossiers ISO et de l’assistant Wi-Fi. Le repli batterie utilise l’API de télémétrie V3.4 déjà installée. Les routes de l’ancienne alimentation, de la jauge Linux et des gestes OLED historiques restent exclues. SHARE et les transferts nécessitent encore l’intégration du stockage et le contrôle de l’éjection. Le hotspot, l’administration des comptes, le nouveau rendu OLED physique et le miroir restent ouverts.

La page originale avec sa barre latérale et l’API système authentifiée ont été ouvertes sur le Pi depuis Chrome. La connexion SSH, le service bouton V3.4 et le démarrage existant ont été conservés. Le test n’a pas forcé de bascule Wi-Fi, d’attachement d’image ni de cycle électrique.

Les sauvegardes privées vérifiées se trouvent dans `/root/portable-original-backups`. Pour retirer ces ajouts, lancer d’abord `bash scripts/install_soldered_tools.sh --rollback`, puis `bash scripts/install_soldered_original.sh --rollback IDENTIFIANT` avec l’identifiant enregistré dans `/usr/local/lib/portable-original/installation`. Les fichiers natifs sont restés à leur emplacement. Le retour retire les fichiers ajoutés et recharge nginx.

## Lot visible RC13.2

Le tableau de bord actif à `/extras/portable-readonly/` affiche la vue d’ensemble RC13.2, le logo du lot Web et les mesures réelles du Pi et du RP2040. Le CSS, le composant DOM et le logo ont été comparés aux empreintes du lot Web préparé avant réemploi. Les liens ouvrent l’interface et la console natives. La page redirige une session absente vers `/login/`, tandis que son API continue de répondre 401. Les modules ISO, SHARE, transferts, Wi-Fi, hotspot et comptes restent inactifs.

L’installation sur le Pi a vérifié la configuration nginx, la page native, le refus de l’API sans session et les fichiers restaurables. Huit valeurs étaient disponibles dans le service après installation. La sauvegarde antérieure à cette activation est `20261221T152830-yvmKlEIn`. Pour revenir à la page précédente, lancer `bash scripts/install_soldered_readonly.sh --rollback 20261221T152830-yvmKlEIn` depuis une copie de cette révision sur le Pi. Le Pi est revenu en lecture seule après l’installation.

Le Pi réel utilise KVMD 4.213-1 et nginx-mainline 1.31.3. La route HTTPS `/extras/portable-readonly/` sert le tableau de bord de consultation avec les composants RC13.2 et un lien vers l’interface native. La configuration native reste en place. Le seul ajout nginx est un upstream sur la boucle locale et une location propre à l’aperçu. Le service utilise la session KVMD native et refuse les méthodes de mutation.

Le Raspberry Pi fournit la charge moyenne, la mémoire et la température. Le RP2040 fournit tension, charge, position et clics. L’exporteur laisse le script V3.4 archivé intact et exécute ses fonctions d’origine. Il observe les réponses `PING3X` déjà lues par ce service, publie au plus une fois par seconde en tmpfs et ignore les erreurs de publication. Les valeurs d’un instantané vieux de plus de 2,5 s sont indisponibles. Le service web n’ouvre pas l’UART.

## Exercices réels et contrôles

- Sauvegarde privée de `/etc`, `/boot`, des extras nginx et du script V3.4, comparée aux empreintes distantes. Les installateurs réalisent également des sauvegardes distinctes, vérifient les empreintes et remettent les partitions en lecture seule.
- nginx a rejeté le premier lot incomplet avant rechargement. Le retour arrière automatique a restauré la configuration native. Après correction, le Pi a confirmé les statuts HTTPS 200 sur la page de connexion, 401 sur une session absente ou invalide, 405 sur POST et 404 sur le chemin d’arrêt du tableau de bord. Le parcours authentifié de navigateur utilise le banc Linux TLS, avec réponses APP32 synthétiques.
- Le pont C a été compilé sur le Pi. Sur PTY, l’essai complet a réussi avec les commandes d’arrêt simulées. Le relevé du pont seul sur PTY était de 120 Kio de PSS et de 0,165 % d’un cœur sur 120 échanges en 12,13 secondes. La mesure reste ponctuelle.
- Sous l’UID du service web réel, sept mesures ont été lues dans Linux et dans le cache V3.4 frais. Les services non observés et les données périmées ne sont pas remplis avec des valeurs de remplacement.
- Sur l’UART physique, V3.4 a été arrêté le temps d’un essai C `--observe` borné par systemd, avec reprise automatique de V3.4. Le pont a reçu un instantané APP32 valide. Ce mode affiche l’indication de test et n’exécute pas la garde d’arrêt. Aucun arrêt ni cycle électrique testé. V3.4 a repris le port et a ensuite publié des instantanés frais via le module de télémétrie.
- Des délais UART V3.4 ont été observés avant l’essai C et lors d’une réactivation de l’exporteur. Leur cause reste à diagnostiquer. Le retour manuel au lancement direct et le retour automatique après échec de réactivation ont été vérifiés. La fenêtre de vérification permet maintenant au service de se relancer et exige plusieurs contrôles consécutifs de fraîcheur. GPIO17 est resté bas aux contrôles.
- Les cinq lots `web`, `iso`, `share`, `wifi` et `accounts` sont préparés et vérifiés sous `/var/lib/pikvm-portable-stage`. Ils restent inactifs. Un seul LUN, aucun outil `fsck.exfat`, USB configuré sans validation du chemin physique et aucun signal détecté sur la requête HDMI.

## Installation et retour

Les scripts `scripts/install_soldered_readonly.sh` et `scripts/install_v34_telemetry.sh` listent leurs destinations en mode `--simulate`. Sur PiKVM, `--install` prépare et vérifie une sauvegarde sous `/root/portable-readonly-backups`. L’installation de l’exporteur redémarre le service V3.4 une fois la racine revenue en lecture seule. La commande `--rollback IDENTIFIANT` de chaque script restaure les fichiers sauvegardés par ce même script. Les identifiants sont affichés à l’installation et conservés dans le journal privé. Un retour à V3.4 sans exporteur utilise la sauvegarde télémétrie. La sauvegarde du tableau de bord et celle des lots inactifs restent indépendantes.

## Travaux ouverts

Les nouveaux essais hors prototype sont décrits dans [UART, miroir OLED et retour arrière APP32](lab-app32.md). Ils ne changent aucun fichier du Pi.

- Activer le reste de RC13.2 par module en conservant le chemin natif. Commencer par ISO sur le LUN existant et tester avec un hôte USB et une image de test. L’ajout du second LUN, le format exFAT, SHARE et les transferts demandent une validation séparée avant activation.
- Séparer les anciennes commandes d’arrêt du module Wi-Fi avant son activation. Vérifier le retour réseau et l’accès SSH sur un poste de secours avant de tester le hotspot. Valider le portail des utilisateurs et permissions avec un compte dédié.
- Observer les pertes UART et éprouver la coordination des écritures natives, des transferts et du redémarrage avant d’activer l’arrêt du pont C. L’export V3.4 garde la liaison existante active en attendant.
- Conserver la procédure APP32 d’origine pour la mise à jour et la récupération. Le mode d’observation n’écrit pas le firmware. Tester un scénario de restauration sur une carte isolée avant une migration de chargeur.
- Les menus OLED, le QR Wi-Fi et le miroir Web nécessitent une extension du protocole et de l’application RP2040. L’encodeur, la batterie et l’OLED de la V3.4 restent utilisables. Le ventilateur reste absent et la sortie n’a pas été activée.
