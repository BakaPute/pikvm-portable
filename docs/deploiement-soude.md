# Déploiement progressif proposé · aucune activation

Le [prototype inventorié](prototype-phase3.md) reste sur le service V3.4. Le [pont C](pont-v34.md) est en essai. Ne pas exécuter les anciens installateurs. Aucun service matériel ni modification de route n'est livré par le préparateur.

## Simulation sans accès matériel

Depuis un clone propre du commit contrôlé, avec Python 3.11 ou supérieur :

```powershell
python scripts/prepare_soldered.py --module web --module iso --module share --module wifi --module accounts
python -m unittest discover -s tests -p test_soldered_stage.py -v
python -m unittest discover -s tests -p test_v34_virtual_board.py -v
```

La commande sans --stage produit le manifeste des chemins et empreintes des fichiers candidats. Ne jamais utiliser un répertoire source contenant des fichiers locaux supplémentaires. Les tests simulent installation, seconde installation, contrôle de dérive, échec et restauration sur dossier temporaire. La carte virtuelle exécute la source APP32 archivée avec broches, horloge, UART, bus et fichiers simulés.

## Après accord pour une étape persistante

Les empreintes EXPECTED dans le préparateur couvrent la version, les noms et le contenu de chaque lot. Un fichier supplémentaire sélectionné par les motifs, un octet inattendu ou une version différente bloque la préparation. Lors d’une évolution, revoir les différences de contenu avant de remplacer les empreintes des seuls lots concernés. Le contrôle suppose un préparateur provenant du dépôt de confiance.

1. Vérifier la clé d'hôte et l'accès de secours, les versions et les montages. Sur image neuve commencer par le socle natif KVMD 4.213 sans matériel historique. La remise en service du contrôleur soudé reste une opération séparée. Conserver hors dépôt les configurations, le stockage et les états systemd avant toute intervention.
2. Préparer un lot à la fois sur copie Linux. Après examen du manifeste, l'option --stage avec --module web installe uniquement une copie inactive privée dans /var/lib/pikvm-portable-stage. Le script contrôle SSH, KVMD, nginx, les services concurrents, le verrou d'installation et les montages. Il interdit l'arrêt par verrou manuel et garde le comportement rw, sync, ro, vérification. Pas de démarrage, de rechargement nginx ou de modification de configuration. Ne pas interrompre le processus. En cas d'interruption vérifier les montages et les verrous avant toute reprise.
3. Chaque lot immuable est identifié par le digest du manifeste. L'index de sélection précédent est sauvegardé avant remplacement atomique. operations.log enregistre les identifiants. En cas de contrôle négatif après écriture, l'index précédent est remis en place. Pour restaurer un index validé, remplacer la sélection de lots par --rollback suivi de l'identifiant numérique affiché, d'abord en simulation, puis avec --stage après accord. Les contenus inactifs restent en place. En cas de dérive le script refuse de les écraser. Ce retour ne restaure aucune donnée utilisateur.
4. L'activation reste à développer et à valider séparément. D'abord API en lecture seule et Web sur route protégée distincte, test des sessions, de la capture et de l'accès natif. Ensuite ISO sur Drive 0, puis ajout explicite du second LUN, outils exFAT, image de test et SHARE sous verrou. Puis Wi-Fi après retrait de l'arrêt direct, puis permissions et portail dédié avec secours SSH. Pour chaque lot vérifier les dépendances, les paramètres privés, le routage, les droits et la restauration avant de passer au suivant.
5. Le pont, les mises à jour du microcontrôleur et la bascule électrique sont exclus de ce programme. Toute activation exige encore un essai d'exclusion mutuelle, de reprise V3.4, de redémarrage sans armement et de protections de stockage. Ne jamais activer deux propriétaires, écrire GPIO17, injecter de signal ou tester une coupure réelle sans autorisation.
