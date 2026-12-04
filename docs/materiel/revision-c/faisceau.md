# Faisceau, brochages et correspondance logicielle

Le [CSV](connexions.csv) décrit chaque borne physique ou fonctionnelle. Les noms `BAT_CELL+` et `BAT_CELL-` désignent la cellule brute. Ils sont distincts de `BAT_PROT+` et de `GND`. Le [JSON](netlist.json) donne la vue inverse des connexions et préserve le statut de chaque borne. Une borne de module sans numéro établi conserve son nom fonctionnel.

## U1 · RP2040-Zero

| Pad Waveshare | GPIO / signal | Type et raccordement |
|---|---|---|
| P1.1 | GP0 / UART0 TX | Sortie vers R8, puis Pi GPIO15 RX |
| P1.2 | GP1 / UART0 RX | Entrée depuis R7, puis Pi GPIO14 TX. Pull-up local activé par le firmware. |
| P1.3 | GP2 / POWER_HOLD | Sortie active HIGH vers R3 / gate Q2. Le firmware banc laisse GP2 en entrée. |
| P1.4 | GP3 / phase A | Entrée pull-up interne, contact A de J2 |
| P1.5 | GP4 / phase B | Entrée pull-up interne, contact B de J2 |
| P1.6 | GP5 / BTN_SENSE | Entrée pull-up interne depuis D3 de Q3. HIGH pendant l’appui, LOW au relâchement. |
| P1.7 | GP6 / I²C1 SDA | Bus partagé avec OLED et MAX conditionnel |
| P1.8 | GP7 / I²C1 SCL | Bus partagé avec OLED et MAX conditionnel |
| P1.9 | GP8 / FAN_PWM | PWM vers R5 / gate Q4 |
| P1.10 | GP9 / PI_LIVE | Entrée pull-down interne. R9 depuis Pi GPIO17. |
| P1.21 / .22 / .23 | 3V3 / GND / VSYS | 3V3_SYS, GND protégé, 5V_SYS |
| P1.11–.20 | GP10–15, GP26–29 | Disponibles. GP26–29 correspondent aussi aux entrées ADC0–ADC3. |
| P2.1–.5 / P3.1–.4 | GP17–21 / GP22–25 | Disponibles sur les pads de la carte Waveshare |
| P3.5 | GND | Masse interne en second point, hors faisceau prévu |
| Interne | GP16 | LED RVB embarquée |
| Sur la carte | BOOTSEL, RESET, USB-C | Programmation et reset. Vérifier la révision physique de la carte avant d'utiliser d’éventuels pads de debug. |

Le schéma Waveshare P1/P2/P3 est la référence de numérotation. Les nombres imprimés dans une vue orientée autrement peuvent désigner les GPIO. L’USB-C embarqué sert au banc et partage le rail VSYS du RP2040-Zero de référence. Isoler la carte du faisceau de puissance quand on la programme depuis USB. [Schéma Waveshare](https://files.waveshare.com/upload/4/4c/RP2040_Zero.pdf)

## U2 · Raspberry Pi Zero 2 W

| Broche physique | Signal | Raccordement |
|---|---|---|
| J8.2 ou J8.4 | 5 V | Une alimentation depuis 5V_SYS. Les deux positions sont des alternatives. |
| J8.6 | GND | Masse protégée commune |
| J8.8 | GPIO14 TX | R7 (1 kΩ) vers GP1 |
| J8.10 | GPIO15 RX | R8 (1 kΩ) depuis GP0 |
| J8.11 | GPIO17 LIVE | R9 (1 kΩ) vers GP9 |
| Pad USB_DP | D+ | J1 D+. Sous la carte, X 22,55 / Y 1,92 mm dans le repère du dessin officiel. |
| Pad USB_DM | D− | J1 D−. Sous la carte, X 24,68 / Y 1,92 mm. |
| Pad OTG | USB ID | X 39,90 / Y 7,42 mm. Aucune connexion externe prévue. |
| J8.1 / J8.17 | 3V3 Pi | Réservé au Pi. Rail distinct de 3V3_SYS. |
| J8.27 / J8.28 | ID_SD / ID_SC | Réservés à l’identification HAT |
| Autres J8 | Voir le CSV | Hors faisceau révision C. GPIO18 était le bouton historique. Vérifier les usages PiKVM avant réaffectation. |

Repérer les pads USB avec le dessin du fabricant et confirmer la continuité jusqu’au micro-USB données sur la carte hors tension. La vue de dessous et son origine font partie du repérage. Le micro-USB alimentation du Pi est une autre entrée possible sur le rail de la carte. [Pads Raspberry Pi](https://www.raspberrypi.com/documentation/computers/zero.html#test-pad-locations) · [Schéma réduit Pi Zero 2 W](https://datasheets.raspberrypi.com/rpizero2/raspberry-pi-zero-2-w-reduced-schematics.pdf)

## J1 · périphérique USB 2.0 alimenté par batterie

| Contacts de référence | Raccordement |
|---|---|
| A4, A9, B4, B9 | USB_VBUS vers M1 CHARGE+. Aucun pont vers 5V_SYS. |
| A1, A12, B1, B12 | GND commun, sous réserve de compatibilité des masses M1 |
| A6 et B6 | D+ commun vers USB_DP |
| A7 et B7 | D− commun vers USB_DM |
| A5 / B5 | CC1 / CC2, une Rd 5,1 kΩ par ligne vers GND en l’absence de Rd intégrée |
| A8 / B8 | SBU1 / SBU2 hors faisceau |
| Autres contacts SuperSpeed | Hors faisceau ou absents de l’embase USB 2.0 |
| Coque | Terminaison de blindage à décider selon le breakout et le PCB |

La capture DAOKAI donne une numérotation alternative à quatre pastilles, 1 VBUS, 2 D−, 3 D+, 4 GND. Les deux vues dans la netlist représentent des alternatives. CC n’est pas accessible sur ces quatre pastilles. Distinguer une fiche d’une embase et mesurer les Rd avant le choix de J1. [Relevé des captures](captures.md)

Certains breakouts exposent directement D+ et D− déjà regroupés. Vérifier les deux orientations du câble et la présence des Rd. Prévoir une paire différentielle courte et de géométrie maîtrisée entre J1 et le Pi. Le montage reste à qualifier pour la détection VBUS et le comportement de la sortie D+/D− quand le Pi est éteint. [USB Type-C, USB-IF](https://www.usb.org/sites/default/files/USB%20Type-C%20Spec%20R2.0%20-%20August%202019.pdf)

## Correspondance des six pages et du logiciel

- **Plan complet, feuilles 1–2.** Les jonctions, les rails et les résistances série donnent les liaisons ci-dessus. GP2 croise D3 de Q2, et BTN croise le tracé de D3 de Q3, sans point. Ces croisements correspondent à des nets distincts.
- **Plan complet, feuille 3.** Les valeurs et numéros de R1 à R13, les bornes G/S/D des sept MOSFET et les extrémités de D1 concordent avec les listes. L’ordre OLED de la feuille reste à contrôler sur le breakout.
- **Plan complet, feuille 4.** Les conditions de raccordement confirment les limites du chargeur simple, les masses, les rappels I²C et le maintien jusqu’à l’arrêt Linux. Le câble USB ne déclenche pas automatiquement la coupure de la charge quand le système fonctionne.
- **Plan sombre, feuille 1.** Les sources Q1A–D sont sur BAT_PROT+, les drains sur BAT_SW+, les gates sur GATE_PWR. D1 a sa cathode sur BTN. Q2 maintient GATE_PWR bas avec GP2 HIGH. Q3 inverse BTN sur GP5.
- **Plan sombre, feuille 2.** Ventilateur entre 5V_SYS et drain Q4. D2 bague au 5 V et anode sur FAN_NEG. R5 est série, R6 est un rappel de gate vers GND.

| Fonction | Constat logiciel | État |
|---|---|---|
| GP0/GP1 et GPIO14/15 | UART0 croisée à 115 200 bauds, 8N1. Pont sur `/dev/serial0`; PL011 réservé avec `disable-bt`. Désactiver console/getty sur la même ligne. | Concordance de configuration. Rôle du port à constater au banc. |
| GP2 et GP5 | Écriture HIGH avant configuration de la sortie en profil révision C. Appui initial ignoré jusqu’au relâchement stable. Q3 donne HIGH à l’appui. | Concordance et tests C hôte |
| GP3 et GP4 | Pull-up internes et décodage quadrature. | Concordance et tests C hôte. Sens mécanique à constater. |
| GP6 et GP7 | I²C1 ; défaut 100 kHz, option 400 kHz. SSD1306 à 0x3C. | Concordance. Mesurer les fronts et l’adresse du matériel réel. |
| GP8 | PWM matériel à 250 Hz par défaut, pleine vitesse au démarrage et sans température valide. Q4 commute le retour. | Concordance et tests C hôte. Ventilateur réel à qualifier. |
| GP9 et GPIO17 | Pull-down RP2040. Overlay `gpio-poweroff` actif HIGH. Le Pi peut accepter une requête UART sans autoriser la coupure. | Concordance logique. Chronogramme du noyau embarqué à mesurer. |
| Jauge U4 | Lecture VCELL/SOC à 0x36 avec l’option MAX17048. Le firmware livré laisse la jauge désactivée. Le code calcule un état de charge et une tension, sans mesurer le courant. | Alternative MAX17043 à identifier avant changement de support ou activation. Une fois le bus validé, le registre VERSION (0x08) peut compléter l’examen du marquage. Un scan I²C ne distingue pas les deux puces, et la version de production n’est pas à elle seule une preuve de référence commerciale. |

La revue n’a identifié aucun échange de broches ou de polarité nécessitant un changement du firmware ou du pont UART. Le contrôle Linux du profil révision C et la configuration de boot sont explicitement conservés en fins de ligne LF lors d’un checkout Windows. Le protocole et les temporisations restent documentés dans le [guide UART](../../rp2040-protocole.md).

[Broches et modes firmware](../../../rp2040/firmware/board.h) · [Initialisation périphériques](../../../rp2040/firmware/peripherals.c) · [État d’alimentation](../../../rp2040/common/control.c) · [Pont Linux](../../../rp2040/pi/bridge.c) · [Overlay](../../../rp2040/pi/config.txt.example)
