# 1. Matériel

[Accueil](../../README.md) · [Installation →](2-installation.md) · [English](../en/1-hardware.md)

Ce guide décrit le montage réel, soudé sur plaque à trous. Les corrections trouvées à l'usage sont incluses.

| Dessus | Dessous |
|---|---|
| <img src="../images/photo-carte-dessus.jpg" alt="Dessus de la carte"> | <img src="../images/photo-carte-dessous.jpg" alt="Dessous de la carte"> |

<img src="../images/photo-ensemble.jpg" width="480" alt="Carte, encodeur, prise USB-C, écran et Pi, reliés par des connecteurs">

- **Schéma complet :** [schema-revision-c.pdf](../../materiel/schema-revision-c.pdf), 4 feuilles
- **Liste des connexions :** [connexions.csv](../../materiel/connexions.csv)

## Composants

| Repère | Composant | Remarque |
|---|---|---|
| U2 | Raspberry Pi Zero 2 W + microSD | 32 Go ou plus conseillés |
| – | Adaptateur HDMI vers CSI (TC358743) et sa nappe | Modèle compatible PiKVM, nappe adaptée au connecteur du Pi Zero |
| U1 | RP2040-Zero | Gère l'alimentation, l'écran et la molette |
| U3 | Écran OLED 0,96", 128×64, SSD1306, I²C | 4 broches : GND, VDD, SCK, SDA |
| U4 | Jauge de batterie MAX17043 ou MAX17048 | **À modifier**, voir plus bas |
| J2 | Encodeur EC11 avec poussoir | 20 crans |
| B1 | Batterie Li-ion 18650, une cellule | 4,2 V maximum |
| M1 | Chargeur USB-C avec protection, 1 cellule, 1 A | Bornes IN, B et OUT séparées |
| M2 | Convertisseur élévateur réglable | Réglé entre 5,0 et 5,1 V |
| J1 | Prise USB-C avec D+ et D− | Résistances de 5,1 kΩ sur CC1 et CC2 (R12, R13 si absentes) |
| Q1A à Q1D | 4 × AO3401 (canal P) | Coupent la batterie |
| Q2, Q3 | 2 × AO3400 (canal N) | Maintien et lecture du bouton |
| D1 | Diode Schottky SS34 | La bague va côté bouton |
| R1, R4 | 10 kΩ | |
| R2 | 1 kΩ | |
| R3 | 100 Ω | |
| R7, R8, R9 | 1 kΩ | Conseillées. Le prototype marche avec des fils directs |
| R10, R11 | 4,7 kΩ | Seulement si l'écran n'a pas ses propres résistances I²C |

Le schéma prévoit aussi un ventilateur (Q4, D2, R5, R6 sur GP8). Il n'est pas monté et le programme ne le pilote pas.

## Principe

```mermaid
flowchart LR
  USB[Prise USB-C] -->|5 V| M1[Chargeur + protection]
  USB -->|D+ D−| PI
  B1[Batterie 18650] <--> M1
  M1 -->|BAT_PROT+| Q1[4 × AO3401]
  Q1 -->|BAT_SW+| M2[Élévateur 5 V]
  M2 --> PI[Pi Zero 2 W]
  M2 --> RP[RP2040-Zero]
  M1 -->|toujours alimentée| J[Jauge]
  BTN[Poussoir] -->|allume| Q1
  RP -->|GP2 maintient| Q1
  RP <-->|série| PI
  PI -->|GPIO17 : arrêt fini| RP
  RP --- OLED[Écran]
  RP --- J
  HDMI[HDMI du PC] --> CSI[Adaptateur CSI] --> PI
```

Appuyer sur le bouton alimente la carte. Le RP2040 met GP2 à l'état haut et garde l'alimentation. Pour éteindre, il attend que Linux ait vraiment fini avant de couper : à l'arrêt, seuls le chargeur et la jauge restent reliés à la batterie.

## Connexions

### Puissance

| De | Vers |
|---|---|
| Batterie + / − | M1 B+ / B− |
| USB-C VBUS / GND | M1 IN+ / IN− |
| M1 OUT+ (**BAT_PROT+**) | Sources de Q1A à Q1D, R1, R2, + de la jauge |
| Drains de Q1A à Q1D (**BAT_SW+**) | M2 VIN+ |
| Grilles de Q1A à Q1D (**GATE_PWR**) | R1, drain de Q2, anode de D1 |
| M2 VOUT+ (**5 V**) | 5V du RP2040, broche 2 ou 4 du Pi |
| M1 OUT− (**GND**) | M2 VIN− et VOUT−, toutes les masses |

B− et OUT− du chargeur **ne doivent pas être reliés** : la protection de la batterie passe entre les deux.

### Commande de l'alimentation

| De | Vers |
|---|---|
| R1 (10 kΩ) | BAT_PROT+ ↔ GATE_PWR |
| R2 (1 kΩ) | BAT_PROT+ ↔ **BTN** |
| Poussoir de l'EC11 | BTN ↔ GND |
| D1 | Anode sur GATE_PWR, bague sur BTN |
| Q2 | Drain GATE_PWR, source GND, grille ← R3 (100 Ω) ← GP2 |
| R4 (10 kΩ) | Grille de Q2 ↔ GND |
| Q3 | Drain GP5, source GND, grille sur BTN |

AO3400 et AO3401 en boîtier SOT-23 : 1 = grille, 2 = source, 3 = drain.

### RP2040-Zero

| Broche | Vers |
|---|---|
| 5V / GND | 5 V / masse |
| 3V3 | VDD de l'écran |
| GP2 | R3, maintien de l'alimentation |
| GP3 / GP4 | A / B de l'EC11, commun à la masse |
| GP5 | Drain de Q3 (état haut = bouton appuyé) |
| GP6 / GP7 | SDA / SCL de l'écran et de la jauge |
| GP11 | GPIO17 du Pi, broche 11 |
| GP12 | GPIO15 (RX) du Pi, broche 10 |
| GP13 | GPIO14 (TX) du Pi, broche 8 |

La masse du Pi se prend sur la broche 6. Ne relie jamais le 3,3 V du Pi à celui du RP2040.

### USB vers le PC contrôlé

D+ et D− de la prise USB-C vont au port **USB** du Pi (pas PWR IN), par les pastilles sous la carte ou par un câble micro-USB. **Le 5 V de ce câble ne doit pas être relié au Pi** : il va seulement au chargeur.

## La jauge à modifier

Beaucoup de cartes rouges « Fuel Gauge » relient les résistances de SDA et SCL à la **batterie**. Une fois l'appareil éteint, un peu de courant passe alors par ces fils vers l'écran et le RP2040. Résultat sur le prototype : des lignes qui défilent sur l'écran éteint, et un RP2040 qui refuse de redémarrer.

Il faut retirer les deux résistances « 472 » concernées :

1. Batterie, Pi et écran débranchés, multimètre en mode bip.
2. Cherche les deux résistances qui bipent d'un côté avec SDA ou SCL, et de l'autre avec le + de la batterie.
3. Dessoude ces deux-là seulement. Une des autres sert à la jauge.
4. Vérifie que SDA et SCL n'ont plus de liaison vers le + de la batterie.

L'écran apporte en général ses propres résistances. On le voit en mesurant environ 20 kΩ entre SDA et SCL, écran branché. Sinon, ajoute R10 et R11 vers le **3V3 du RP2040**.

## Contrôles avant la première mise sous tension

**Sans batterie, au multimètre :**

- [ ] Pas de court-circuit entre BAT_PROT+, BAT_SW+, 5 V, 3V3 et GND
- [ ] BAT_PROT+ et BAT_SW+ ne sont pas reliés
- [ ] SDA et SCL : ni reliés entre eux, ni au + de la batterie
- [ ] D1 dans le bon sens, bague côté bouton
- [ ] Polarité de la batterie vérifiée sur le connecteur

**Avec la batterie, Pi et RP2040 non branchés :**

- [ ] Bouton relâché : 0 V à la sortie du convertisseur
- [ ] Bouton appuyé : règle le convertisseur entre 5,0 et 5,1 V
- [ ] Bouton relâché : la tension retombe

**Avec le RP2040 [déjà programmé](2-installation.md#2-préparer-le-rp2040), sans le Pi :**

- [ ] Appuie environ 2 s : l'écran s'allume et reste allumé une fois le bouton relâché
- [ ] Appuie 3 s, relâche, puis confirme : tout se coupe
- [ ] Une fois éteint, environ 0 V entre 3V3 et GND, et rien sur l'écran

Branche le Pi seulement quand tout est bon.

## Pour un futur PCB

- Garde des pistes larges et courtes entre la batterie, Q1 et le convertisseur.
- Mets les résistances I²C sur le 3V3 du RP2040, jamais sur la batterie.
- Ajoute R7 à R9 : elles limitent le courant entre deux cartes dont une seule serait alimentée.
- Prévois une paire D+/D− courte et côte à côte.
- Un circuit de partage de charge permettrait de charger en marche dans de bonnes conditions. Le chargeur actuel ne le gère pas.
- Laisse RESET et BOOT du RP2040 accessibles.
