# 5. Troubleshooting

[← How it works](4-how-it-works.md) · [Home](../../README.en.md) · [Modules →](6-modules.md) · [Français](../fr/5-depannage.md)

## Power and display

| Symptom | Likely cause | Fix |
|---|---|---|
| The Pi only runs while I press, display dark | The RP2040 did not start | Keep the knob pressed, briefly press **RESET** (not BOOT), release when the display turns on. If it comes back, see the [gauge](1-hardware.md#modifying-the-gauge) |
| Lines scroll on the switched-off display | Current fed back through the gauge | Remove its two I²C resistors tied to the battery |
| Nothing turns on | Empty battery or tripped protection | Charge, then measure the charger output and the 5 V with the button pressed |
| « Liaison perdue » (link lost) | Service stopped or serial port busy | `journalctl -b -u portable-api`, then run `install.sh` again |
| Shutdown refused | Image attached to the PC or upload in progress | The display gives the reason: eject, then retry |
| Linux stops but the power stays on | GPIO17 or the `gpio-poweroff` line missing | Check pin 11 and `/boot/config.txt`, run `install.sh` again |
| Slow display | I²C resistors too weak | Add R10 and R11 (4.7 kΩ) to 3V3 |
| Every other detent, or two at once | Different knob model | **Réglages > Écran > Sensibilité** (sensitivity) |

## KVM

| Symptom | Fix |
|---|---|
| « Le PC n'envoie pas d'image » (no picture) | Check the HDMI cable and the ribbon, then **Réveiller le PC** (wake the PC) |
| « USB non relié au PC » (USB not connected) | Use the Pi's USB port, not PWR IN, and a data cable |
| Keyboard or mouse stuck | **Options > Réparer** (repair) |
| Pointer does not move in the BIOS | **Options > Type de souris > Relative**, when offered |
| Wrong letters in pasted text | **Clavier de la machine contrôlée** (controlled PC keyboard): Anglais US for a BIOS |
| Mouse offset near the edges | **Options > Format de l'écran du PC** (PC display format) |
| The virtual USB stick does not appear on the PC | Wait a few seconds, then detach and attach it again. Otherwise, **Options > Réparer** (repair) |
| The PC offers to repair the virtual USB stick | It was detached without being ejected. Accept, then eject it from the PC next time |
| Choppy picture | **Options > Économe** (economy), or move closer to the Wi-Fi |

## Reaching the Pi

- **Unknown address:** the display's home page, or its QR code.
- **No network:** turn on the access point from the display's Wi-Fi page.
- **The web page does not answer:** PiKVM's original home stays at `/index.html` and its KVM at `/kvm/`.
- **SSH says "REMOTE HOST IDENTIFICATION HAS CHANGED":** normal after a reinstall. Run `ssh-keygen -R PI-ADDRESS`.

## Going back to a clean state

1. **The web interface:** run `install.sh` again. It restores every file and keeps the settings.
2. **The Pi:** [flash the card again](2-installation.md), then run `install.sh`. The RP2040 does not need touching.
3. **The RP2040:** disconnect the battery and the Pi, then [copy the `.uf2` file again](2-installation.md#2-prepare-the-rp2040).
4. **An older version:** every state is in the [Git history](../../../../commits/main). To install a specific version:

```
curl -fsSL https://raw.githubusercontent.com/BakaPute/pikvm-portable/main/install.sh | PORTABLE_REF=commit-number bash
```

## Useful information when investigating

```
journalctl -b -u portable-api      # display, Wi-Fi and ISO service
journalctl -b -u kvmd              # keyboard, mouse, video
vcgencmd get_throttled             # 0x0 = healthy power supply
```

Read these logs before publishing them: they may contain your network names.
