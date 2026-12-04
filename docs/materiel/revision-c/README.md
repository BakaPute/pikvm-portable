# Référence matérielle PiKVM Portable · révision C

**Statut expérimental.** Revue documentaire des six pages d’origine, du câblage fourni et de la branche `codex/rp2040-rev-c`. Les contrôles électriques et les essais sur le matériel réel restent à faire. Ce dossier décrit le faisceau prévu et ses conditions d’application avant le routage d’un PCB.

| Document | Contenu |
|---|---|
| [Plan complet en quatre feuilles](sources/schema-revision-c-composants-peripheriques.pdf) | Faisceau couleur et noir et blanc, résistances, nomenclature, séquences et conditions de raccordement |
| [Plan simplifié en deux feuilles](sources/schema-simplifie-sombre-revision-c.pdf) | Démarrage, maintien et ventilateur |
| [Captures commerciales et brochages](captures.md) | Sept captures, identification du lot, passifs visibles et limites par module |
| [BOM et fiches techniques](bom.md) | Familles identifiées, valeurs déclarées, caractéristiques constructeur et références physiques à relever |
| [Faisceau et GPIO](faisceau.md) | Affectations physiques, renvois dans les plans et rapprochement avec le firmware et le service UART |
| [Connexions CSV](connexions.csv) | Vue composant par composant, y compris les contacts réservés ou hors faisceau |
| [Netlist JSON](netlist.json) | Index inverse des 30 nets, avec statut de chaque contact et bornes hors faisceau |
| [Revue électrique et essais](validation.md) | Calculs, séquence d’alimentation, consommation, risques, critères d’arrêt et étapes de banc |

Les PDF sont des copies octet pour octet des fichiers fournis. Le plan complet porte la date du 1er décembre 2026. Ses feuilles 1 et 2 représentent le même faisceau. Ses feuilles 3 et 4 donnent les conventions de brochage et les limites électriques. Les deux vues simplifiées couvrent les sous-ensembles de puissance correspondants. Les croisements sans point ne sont pas des jonctions.

## Photos et identification

Les PDF d’origine n’embarquent aucune photo. Les sept captures commerciales reçues ensuite sont archivées dans [captures](captures) et commentées dans [le relevé des modules](captures.md). Elles identifient les offres commerciales et certains marquages. Les variantes physiques et les caractéristiques absentes restent à vérifier sur les pièces.

Pour confirmer les références du lot physique, les vues utiles sont les deux faces de M1, M2, U3, U4, J1 et J2 avec inscriptions lisibles, un gros plan des MOSFET et diodes, l’étiquette de l’accu et celle du ventilateur. Une règle visible sur les modules permettra de relever dimensions, entraxes et encombrement. Les numéros de lot ou codes d’identification personnels peuvent être masqués dans les fichiers destinés au dépôt public.

## Utilisation pour le PCB

Le CSV est en UTF-8 séparé par des virgules. Le JSON regroupe les broches par net. Le statut signale les options, liens conditionnels et broches dont l’implantation dépend de la référence reçue. Les deux ensembles sont destinés à l’audit et à la reprise manuelle dans l’outil de CAO. Les empreintes et le contrôle ERC appartiennent au futur projet PCB. Les contacts d’une même alimentation déjà communs à l’intérieur d’une carte peuvent apparaître en alternative.
