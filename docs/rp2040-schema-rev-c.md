# Schéma de câblage révision C · document de laboratoire

Transcription du câblage fourni pour la migration. Ce schéma fonctionnel est expérimental. Les références du BMS, du chargeur, du step-up et du breakout MAX17048 restent à confirmer.

```mermaid
flowchart LR
    ACCU["Accu 18650 · 2 000 mAh"] --> BMS["BMS · sorties protégées"]
    BMS --> P["BAT+ protégé"]
    BMS --> GND["GND commun protégé"]
    P --> Q1["Q1A à Q1D · AO3401 en parallèle<br/>sources côté BAT+, drains côté step-up"]
    Q1 --> BOOST["Step-up 5 V"] --> V5["5V_SYS"]
    V5 --> RP["RP2040-Zero"]
    V5 --> PI["Pi Zero 2 W"]
    P --- R1["R1 · 10 kΩ"] --- GATE["GATE_PWR"] --- Q1
    GATE -->|"Anode D1 → cathode"| BTN["BTN"]
    P --- R2["R2 · 1 kΩ"] --- BTN
    BTN --- SW["Poussoir EC11"] --- GND
    GATE --- Q2["Q2 · AO3400<br/>drain GATE_PWR, source GND"] --- GND
    RP -->|"GP2 · R3 100 Ω"| Q2
    BTN -->|"Gate"| Q3["Q3 · AO3400<br/>drain GP5, source GND"]
    Q3 --- GND
    Q3 --> RP
```

D1 et D2 sont des SS34. R4, 10 kΩ, relie la gate de Q2 à GND. Le drain de Q3 est lu sur GP5 avec le pull-up interne. Le poussoir relie BTN à GND lorsqu’il est appuyé et GP5 lit alors HIGH.

| Liaison | Raccordement |
|---|---|
| UART Pi vers RP2040 | GPIO14, broche 8 → 1 kΩ → GP1 |
| UART RP2040 vers Pi | GP0 → 1 kΩ → GPIO15, broche 10 |
| État de fin d’arrêt | GPIO17, broche 11 → 1 kΩ → GP9, pull-down interne |
| Encodeur EC11 | A → GP3, B → GP4, commun à GND, pull-up internes |
| I²C1 | GP6 SDA et GP7 SCL vers SSD1306 et jauge, pull-up adaptés au rail commuté 3,3 V |
| OLED | 3,3 V du RP2040, GND commun, adresse 0x3C |
| Jauge MAX | Batterie protégée et GND commun, adresse 0x36. Vérifier les pull-up et l’absence de réalimentation avant raccordement. |
| Ventilateur deux fils | Positif → 5V_SYS. Négatif → drain Q4 AO3400. Source Q4 → GND, gate → GP8 via R5 100 Ω et → GND via R6 10 kΩ. D2 a son anode côté négatif du ventilateur et sa cathode sur 5V_SYS. |
| Alimentation et masse du Pi | 5V_SYS → broche 2 ou 4, GND commun → broche 6. Les deux rails 3,3 V restent isolés. |

Le port USB-C externe est prévu pour les données du PiKVM et la recharge. Le raccordement VBUS, les protections contre les retours de courant et la recharge simultanée seront définis après la sélection du module de charge et la validation électrique. Le plan de validation se trouve dans le [guide de migration](rp2040-rev-c.md).
