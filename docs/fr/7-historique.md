# 7. Historique

[← Modules](6-modules.md) · [Accueil](../../README.md) · [English](../en/7-history.md)

Ce projet a été refait plusieurs fois. Voici ce qui a été essayé, ce qui est resté, et pourquoi. Les anciens fichiers sont dans la branche [`archive/avant-refonte`](../../../../tree/archive/avant-refonte).

## Chronologie

| Date (2026) | Étape |
|---|---|
| 19 septembre | **Première version.** Pi Zero 2 W, batterie 18650, coupure par relais, bouton et écran OLED reliés directement au Pi |
| 20 septembre | Écran enrichi, transfert USB, premier gestionnaire d'ISO |
| 15 octobre | Gestionnaire d'images avec dossiers |
| 29 octobre | PIKVM-SHARE, un second lecteur USB partagé avec le PC |
| 2 au 6 novembre | **Portable OS**, RC1 à RC13.2 : interface complète, comptes, permissions, écran simulé |
| 1er au 4 décembre | **Révision C.** Le relais laisse la place à des MOSFET pilotés par un RP2040. Premier programme en C |
| 21 et 22 décembre | Prototype soudé. Programme MicroPython V3.4 : arrêt sûr, transfert par la liaison série, écran dessiné par le RP2040 |
| 23 décembre | **Nouveau départ** sur une image PiKVM neuve. Interface à modules, Wi-Fi, Réglages |
| 24 décembre | ISO et mode clé USB, programme d'écran 4.0 à 4.4, correction de la jauge, nouveau KVM, ce dépôt |
| 25 décembre | Clé USB virtuelle, souris juste sur les écrans qui ne sont pas en 16:9, KVM sur téléphone pliable, dossiers et images récentes dans le KVM. Programme d'écran 4.6 : accueil à part, retour automatique. Mise à jour depuis l'appareil. Suivi de la batterie. Sauvegarde des réglages. Service quatre fois plus léger |
| 26 décembre | Programme d'écran 4.8 : mêmes fonctions, 15 % plus petit |

## Décisions et leçons

**Le RP2040 garde l'alimentation, pas le Pi.** Avec le relais, le Pi se maintenait lui-même allumé, et une erreur de programme pouvait couper trop tôt ou jamais. Le RP2040 démarre en moins de deux secondes et attend une preuve que Linux a fini.

**L'écran est dessiné par le RP2040.** Quand le Pi envoyait chaque image par la liaison série, la molette paraissait en retard. Maintenant, le Pi envoie des données et le RP2040 réagit tout de suite.

**Une interface à modules plutôt qu'un bloc.** Portable OS remplaçait beaucoup de PiKVM et dépendait de sa version. La version actuelle n'en modifie aucun fichier de programme, se retire en une commande et accepte des ajouts indépendants.

**Un disque n'a qu'un propriétaire.** Partager le même stockage entre le Pi et le PC risque de le corrompre. Le prêt du stockage le donne donc entièrement, puis le reprend. La clé USB virtuelle suit la même règle : un seul des deux y écrit, l'autre ne fait que la relire.

**La jauge réalimentait l'appareil éteint.** Symptômes : des lignes sur l'écran après l'arrêt, puis un RP2040 bloqué au démarrage. Aucun programme ne pouvait corriger ça : les résistances I²C de la jauge étaient reliées à la batterie. Deux résistances retirées ont réglé les deux pannes. [Explication et réparation](1-materiel.md#la-jauge-à-modifier).

**La luminosité se règle en regardant l'écran.** Baisser le seul contraste ne suffisait pas. Le minimum actuel a été trouvé par essais : en dessous, cet écran reste noir.

**Tester sans l'appareil.** Le RP2040 est émulé avec le vrai MicroPython. Ça a permis de trouver des blocages de démarrage et d'arrêt avant qu'ils arrivent sur la carte.

## Abandonné, mais récupérable dans l'archive

- Programme du RP2040 en C et ses fichiers UF2
- Comptes multiples et permissions détaillées
- PIKVM-SHARE, remplacé par la clé USB virtuelle
- Commande de ventilateur, prévue sur le schéma mais jamais montée

## Idées pour la suite

- PCB dédié avec partage de charge
- Ventilateur 12 V réglé selon la température
