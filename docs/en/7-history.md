# 7. History

[← Modules](6-modules.md) · [Home](../../README.en.md) · [Français](../fr/7-historique.md)

This project was rebuilt several times. Here is what was tried, what stayed, and why. Earlier files are in the [`archive/avant-refonte`](../../../../tree/archive/avant-refonte) branch.

## Timeline

| Date (2026) | Step |
|---|---|
| 19 September | **First version.** Pi Zero 2 W, 18650 battery, relay cut-off, button and OLED display wired straight to the Pi |
| 20 September | Richer display, USB transfer, first ISO manager |
| 15 October | Image manager with folders |
| 29 October | PIKVM-SHARE, a second USB drive shared with the PC |
| 2 to 6 November | **Portable OS**, RC1 to RC13.2: full interface, accounts, permissions, simulated display |
| 1 to 4 December | **Revision C.** The relay gives way to MOSFETs driven by an RP2040. First program in C |
| 21 and 22 December | Soldered prototype. MicroPython program V3.4: safe shutdown, transfer over the serial link, display drawn by the RP2040 |
| 23 December | **Fresh start** on a new PiKVM image. Modular interface, Wi-Fi, Settings |
| 24 December | ISO and USB drive mode, display program 4.0 to 4.4, gauge fix, new KVM, this repository |
| 25 December | Virtual USB stick, accurate mouse on displays that are not 16:9, KVM on foldable phones, folders and recent images in the KVM. Display program 4.6: separate home page, automatic return. Update from the device. Battery tracking. Settings backup. Service four times lighter |
| 26 December | Display program 4.8: same features, 15% smaller |

## Decisions and lessons

**The RP2040 holds the power, not the Pi.** With the relay, the Pi kept itself on, and a software mistake could cut too early or never. The RP2040 starts in under two seconds and waits for proof that Linux has finished.

**The RP2040 draws the display.** When the Pi sent every picture over the serial link, the knob felt late. Now the Pi sends data and the RP2040 reacts at once.

**A modular interface rather than one block.** Portable OS replaced much of PiKVM and depended on its version. The current one modifies none of its program files, is removed with one command and accepts independent additions.

**A disk has one owner.** Sharing the same storage between the Pi and the PC risks corrupting it. Lending the storage therefore hands it over entirely, then takes it back. The virtual USB stick follows the same rule: only one side writes to it, the other just reads it again.

**The gauge was powering the switched-off device.** Symptoms: lines on the display after shutdown, then an RP2040 stuck at start. No program could fix that: the gauge's I²C resistors were tied to the battery. Removing two resistors solved both faults. [Explanation and repair](1-hardware.md#modifying-the-gauge).

**Brightness is tuned by looking at the display.** Lowering contrast alone was not enough. The current minimum was found by trial: below it, this display stays black.

**Testing without the device.** The RP2040 is emulated with the real MicroPython. This caught start and shutdown lock-ups before they reached the board.

## Dropped, but recoverable from the archive

- RP2040 program in C and its UF2 files
- Multiple accounts and detailed permissions
- PIKVM-SHARE, replaced by the virtual USB stick
- Fan control, on the schematic but never fitted

## Ideas for later

- Dedicated PCB with power-path charging
- 12 V fan driven by temperature
