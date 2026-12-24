# 1. Hardware

[Home](../../README.en.md) · [Installation →](2-installation.md) · [Français](../fr/1-materiel.md)

This guide describes the real build, soldered on perfboard. Fixes found in use are included.

| Top | Bottom |
|---|---|
| <img src="../images/photo-carte-dessus.jpg" alt="Top of the board"> | <img src="../images/photo-carte-dessous.jpg" alt="Bottom of the board"> |

<img src="../images/photo-ensemble.jpg" width="480" alt="Board, encoder, USB-C socket, display and Pi, joined by connectors">

- **Full schematic:** [schema-revision-c.pdf](../../materiel/schema-revision-c.pdf), 4 sheets, in French
- **Connection list:** [connexions.csv](../../materiel/connexions.csv)

## Parts

| Ref. | Part | Note |
|---|---|---|
| U2 | Raspberry Pi Zero 2 W + microSD | 32 GB or more recommended |
| – | HDMI to CSI adapter (TC358743) and its ribbon | PiKVM-compatible model, ribbon matching the Pi Zero connector |
| U1 | RP2040-Zero | Handles power, display and knob |
| U3 | 0.96" OLED display, 128×64, SSD1306, I²C | 4 pins: GND, VDD, SCK, SDA |
| U4 | MAX17043 or MAX17048 fuel gauge | **Needs a modification**, see below |
| J2 | EC11 encoder with push switch | 20 detents |
| B1 | Li-ion 18650 battery, single cell | 4.2 V maximum |
| M1 | USB-C charger with protection, 1 cell, 1 A | Separate IN, B and OUT terminals |
| M2 | Adjustable step-up converter | Set between 5.0 and 5.1 V |
| J1 | USB-C socket with D+ and D− | 5.1 kΩ resistors on CC1 and CC2 (R12, R13 if missing) |
| Q1A to Q1D | 4 × AO3401 (P-channel) | Switch the battery |
| Q2, Q3 | 2 × AO3400 (N-channel) | Power hold and button sensing |
| D1 | SS34 Schottky diode | Stripe on the button side |
| R1, R4 | 10 kΩ | |
| R2 | 1 kΩ | |
| R3 | 100 Ω | |
| R7, R8, R9 | 1 kΩ | Recommended. The prototype works with direct wires |
| R10, R11 | 4.7 kΩ | Only if the display has no I²C resistors of its own |

The schematic also shows a fan (Q4, D2, R5, R6 on GP8). It is not fitted and the program does not drive it.

## Principle

```mermaid
flowchart LR
  USB[USB-C socket] -->|5 V| M1[Charger + protection]
  USB -->|D+ D−| PI
  B1[18650 battery] <--> M1
  M1 -->|BAT_PROT+| Q1[4 × AO3401]
  Q1 -->|BAT_SW+| M2[5 V step-up]
  M2 --> PI[Pi Zero 2 W]
  M2 --> RP[RP2040-Zero]
  M1 -->|always powered| J[Fuel gauge]
  BTN[Push switch] -->|turns on| Q1
  RP -->|GP2 holds| Q1
  RP <-->|serial| PI
  PI -->|GPIO17: shutdown done| RP
  RP --- OLED[Display]
  RP --- J
  HDMI[PC HDMI] --> CSI[CSI adapter] --> PI
```

Pressing the button powers the board. The RP2040 drives GP2 high and keeps the power on. To switch off, it waits until Linux has really finished before cutting: once off, only the charger and the gauge stay connected to the battery.

## Connections

### Power

| From | To |
|---|---|
| Battery + / − | M1 B+ / B− |
| USB-C VBUS / GND | M1 IN+ / IN− |
| M1 OUT+ (**BAT_PROT+**) | Sources of Q1A to Q1D, R1, R2, gauge + |
| Drains of Q1A to Q1D (**BAT_SW+**) | M2 VIN+ |
| Gates of Q1A to Q1D (**GATE_PWR**) | R1, drain of Q2, anode of D1 |
| M2 VOUT+ (**5 V**) | RP2040 5V, Pi pin 2 or 4 |
| M1 OUT− (**GND**) | M2 VIN− and VOUT−, all grounds |

The charger's B− and OUT− **must not be joined**: the battery protection sits between them.

### Power control

| From | To |
|---|---|
| R1 (10 kΩ) | BAT_PROT+ ↔ GATE_PWR |
| R2 (1 kΩ) | BAT_PROT+ ↔ **BTN** |
| EC11 push switch | BTN ↔ GND |
| D1 | Anode on GATE_PWR, stripe on BTN |
| Q2 | Drain GATE_PWR, source GND, gate ← R3 (100 Ω) ← GP2 |
| R4 (10 kΩ) | Gate of Q2 ↔ GND |
| Q3 | Drain GP5, source GND, gate on BTN |

AO3400 and AO3401 in SOT-23: 1 = gate, 2 = source, 3 = drain.

### RP2040-Zero

| Pin | To |
|---|---|
| 5V / GND | 5 V / ground |
| 3V3 | Display VDD |
| GP2 | R3, power hold |
| GP3 / GP4 | EC11 A / B, common to ground |
| GP5 | Drain of Q3 (high = button pressed) |
| GP6 / GP7 | SDA / SCL of the display and the gauge |
| GP11 | Pi GPIO17, pin 11 |
| GP12 | Pi GPIO15 (RX), pin 10 |
| GP13 | Pi GPIO14 (TX), pin 8 |

Take the Pi ground from pin 6. Never join the Pi's 3.3 V to the RP2040's.

### USB to the controlled PC

D+ and D− from the USB-C socket go to the Pi's **USB** port (not PWR IN), through the pads under the board or a micro-USB cable. **The 5 V of that cable must not reach the Pi**: it only goes to the charger.

## Modifying the gauge

Many red "Fuel Gauge" boards tie the SDA and SCL resistors to the **battery**. Once the device is off, a little current then flows through those wires into the display and the RP2040. On the prototype this caused lines scrolling on the switched-off display, and an RP2040 that refused to restart.

Remove the two "472" resistors involved:

1. Disconnect the battery, Pi and display. Set the multimeter to continuity.
2. Find the two resistors that beep with SDA or SCL on one side and with battery + on the other.
3. Remove only those two. One of the others is needed by the gauge.
4. Check that SDA and SCL no longer have a path to battery +.

The display usually brings its own resistors: with it connected, you measure about 20 kΩ between SDA and SCL. If not, add R10 and R11 to the **RP2040's 3V3**.

## Checks before first power-up

**Without the battery, using a multimeter:**

- [ ] No short between BAT_PROT+, BAT_SW+, 5 V, 3V3 and GND
- [ ] BAT_PROT+ and BAT_SW+ are not joined
- [ ] SDA and SCL: not joined together, nor to battery +
- [ ] D1 the right way round, stripe on the button side
- [ ] Battery polarity checked at the connector

**With the battery, Pi and RP2040 disconnected:**

- [ ] Button released: 0 V at the converter output
- [ ] Button pressed: set the converter between 5.0 and 5.1 V
- [ ] Button released: the voltage drops

**With the RP2040 [already programmed](2-installation.md#2-prepare-the-rp2040), without the Pi:**

- [ ] Press for about 2 s: the display turns on and stays on after release
- [ ] Press for 3 s, release, then confirm: everything switches off
- [ ] Once off, about 0 V between 3V3 and GND, and nothing on the display

Connect the Pi only when everything passes.

## For a future PCB

- Keep traces between the battery, Q1 and the converter wide and short.
- Pull I²C up to the RP2040's 3V3, never to the battery.
- Add R7 to R9: they limit the current between two boards when only one is powered.
- Route D+/D− as a short, close pair.
- A power-path circuit would allow proper charging while running. The current charger does not handle it.
- Keep the RP2040's RESET and BOOT reachable.
