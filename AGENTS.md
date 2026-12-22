# Consignes de développement PiKVM Portable OS

À la reprise, lire le [journal de la reprise sur le prototype](docs/activation-consultation.md) puis la [méthode SSH](docs/prototype-phase3.md#accès-ssh-existant). Vérifier l’état des services et les sauvegardes avant d’ouvrir une nouvelle fenêtre de maintenance.

Pour l’OLED physique, reprendre à la fenêtre de transfert décrite dans le journal. Le relais est installé sur le Pi et l’essai APP32 est préparé sur disque. Le transfert requiert l’appui du propriétaire. Ne promouvoir le candidat qu’après avoir qualifié la récupération sur la carte.

## Synchronisation GitHub

Le dépôt de référence est https://github.com/BakaPute/pikvm-portable. La branche de développement actuelle est `codex/rp2040-rev-c`. Le propriétaire autorise de façon permanente les commits et leur publication sur cette branche. La synchronisation se fait à chaque étape significative.

1. Vérifier la branche, les URL de lecture et d’écriture de `origin`, l’état local, les modifications et les fichiers non suivis. Actualiser les références distantes avant de publier.
2. Examiner les fichiers à indexer et exécuter les tests concernés. Consigner ce qui a été exécuté, les échecs et les limites de validation.
3. Mettre à jour la documentation de la branche avec les versions, l’architecture, l’avancement, les problèmes connus et le travail restant. Distinguer une simulation, un test logiciel et une validation matérielle réelle.
4. Indexer les fichiers revus et créer un commit au message explicite. Inclure les sources du firmware et du service UART, les configurations, les scripts de compilation, les tests, les schémas disponibles, les procédures d’installation et de retour arrière et les résultats de validation utiles.
5. Publier sur `origin/codex/rp2040-rev-c` par avance rapide. Utiliser un refspec explicite, par exemple `git push -u origin HEAD:refs/heads/codex/rp2040-rev-c`. Si la branche distante a évolué, examiner et intégrer ses commits avant de retenter la publication.
6. Comparer les SHA de `git rev-parse HEAD` et de `git ls-remote --heads origin refs/heads/codex/rp2040-rev-c`. Vérifier l’état du dépôt et signaler toute divergence ou modification locale restante.
7. Ouvrir les workflows GitHub du SHA publié, attendre leur conclusion et relever les liens et résultats. Un push réussi confirme le transfert du commit.
8. Pour chaque nouvel échec, lire les journaux du job concerné, corriger la cause et répéter les tests locaux, la publication et la vérification des workflows. Signaler un blocage externe avec son motif et le lien du run.

## Protection des données et limites

- Exclure les mots de passe, clés privées, jetons, identifiants de connexion, paramètres privés, sauvegardes de production et journaux bruts contenant des données confidentielles. Vérifier les fichiers indexés, y compris les configurations, fixtures et résultats de validation.
- Demander uniquement l’intervention indispensable si l’authentification GitHub bloque la publication. Utiliser un gestionnaire d’identifiants ou une connexion GitHub autorisée. Garder les secrets hors du dépôt, des commandes et des messages.
- Éviter toute réécriture de la branche distante. Un force push exige une autorisation explicite. Garder `main` hors de la synchronisation et de toute fusion automatique.
- Identifier les firmwares, schémas et fonctionnalités expérimentaux comme tels. Le déploiement sur le PiKVM de production exige une autorisation distincte.

## Référence matérielle révision C

Lire [l’inventaire réel](docs/prototype-phase3.md) avant toute proposition de déploiement. SSH avec contrôle strict des clés d’hôte, sauvegardes privées hors dépôt. Un seul LUN observé. Ne jamais ouvrir ttyAMA0 pour diagnostiquer le service actif. Tester le nouveau pont avec des pseudo-terminaux hors prototype. Présenter les lots, la simulation et le retour arrière avant intervention persistante.

Pour le prototype soudé, lire [la reprise V3.4](docs/reprise-v34.md). Préserver les octets du banc et les PDF historiques. GP12/13 utilisent exclusivement ttyAMA0 côté Pi, GP11 reçoit GPIO17 réservé au noyau. Aucun second service UART, aucun maintien Linux. GP2 haut immédiatement, coupure uniquement après armement UART valide, séquence complète et relâchement stable. Un défaut ou un délai ne doit jamais provoquer de coupure. Ne pas simuler GPIO17 sur le matériel armé. Ne jamais réinitialiser ou flasher le RP2040 si Linux dépend de GP2. Déploiement persistant, flash, arrêt et redémarrage physiques exigent chacun un accord préalable pour l’étape.

Consulter le [dossier matériel de référence](docs/materiel/revision-c/README.md) avant de modifier le faisceau, les GPIO ou un réglage électrique. Conserver les PDF originaux tels quels et signaler les écarts entre les plans, la netlist et les composants reçus. Documenter séparément les résultats de banc.

## Artefacts RP2040

Consulter [le pont APP32](docs/pont-v34.md) et [le déploiement par lots](docs/deploiement-soude.md). Garder la simulation par défaut. Les essais d’arrêt et de refus s’exécutent sur PTY. L’observation UART réelle utilise un propriétaire exclusif, laisse l’arrêt désarmé et doit restaurer V3.4 à la fin.

Versionner dans `rp2040/artifacts/` les petits UF2 du dernier jalon documenté, avec `SHA256SUMS`. Vérifier chaque empreinte et documenter le profil, la version du SDK et les options de construction. L’historique Git conserve les jalons précédents. Garder les fichiers intermédiaires de compilation et les images de test hors de Git. Si la taille ou le nombre des binaires augmente sensiblement, utiliser un stockage d’artefacts sur GitHub après accord pour toute publication de version, en gardant les sources, les options et les empreintes dans Git.
