<div align="center">

# PiKVM Portable

**A battery-powered KVM that fits in your hand: a PC's screen, keyboard and mouse from any browser or phone.**

[Français](README.md) · English

<img src="docs/images/photo-ecran.jpg" width="420" alt="The device running: Raspberry Pi Zero 2 W and the menu display">

</div>

PiKVM Portable builds on [PiKVM](https://pikvm.org) for the Raspberry Pi Zero 2 W and adds a battery, a small display with a rotary knob, and a new web interface. Connect a PC over HDMI and USB, and control it remotely, even in the BIOS or with no system installed.

> The web pages, the on-device display and the code comments are in French. These guides give the English meaning of the labels you need.

## What it does

| | |
|---|---|
| **KVM** | H.264 video, keyboard, mouse, touch gestures, zoom, shortcuts, BIOS entry, pasted text |
| **ISO images** | Resumable browser uploads, folders, booting a PC from them, lending the storage over the cable |
| **Virtual USB stick** | Files exchanged both ways with the controlled PC, while the KVM and an ISO image keep working |
| **Display and knob** | Everything works without the web page: Wi-Fi, ISO, KVM, battery, system. Connection QR codes |
| **Wi-Fi** | Change network from the display or the web, access point when nothing is around |
| **Power** | Push-button start, clean shutdown followed by a full cut-off, automatic low-battery shutdown |
| **Battery** | Charge curve, measured battery life, estimated consumption by use, alerts, saving mode |
| **Extensible** | A module adds its web page, settings and display page with a few files |

<img src="docs/images/web-kvm.png" alt="The KVM page on a computer">

<img src="docs/images/web-kvm-telephone.png" alt="The KVM page on a phone: touchpad, keys, shortcuts, ISO images">

<img src="docs/images/ecran-pages.png" alt="Pages of the on-device display">

<sub>Screenshots come from the test bench: the PC picture and the networks shown are fictional.</sub>

## Build your own in three steps

1. **[Build the board](docs/en/1-hardware.md)**: parts, schematic, wire-by-wire connections, and checks before connecting the battery.
2. **[Prepare the RP2040](docs/en/2-installation.md#2-prepare-the-rp2040)**: copy a single file over USB.
3. **[Install the Pi](docs/en/2-installation.md#3-install-on-the-pi)**: flash the official PiKVM image, then run as root:

```
curl -fsSL https://raw.githubusercontent.com/BakaPute/pikvm-portable/main/install.sh | bash
```

The script installs everything and restarts the Pi. Run the same command again to update.

> [!WARNING]
> This build uses a lithium-ion battery. Complete every check in the [hardware guide](docs/en/1-hardware.md#checks-before-first-power-up) before connecting it, and do not leave the first charge unattended.

## Find your way around

| Guide | For |
|---|---|
| [1. Hardware](docs/en/1-hardware.md) | Building the board |
| [2. Installation](docs/en/2-installation.md) | Installing, updating, removing |
| [3. Usage](docs/en/3-usage.md) | Gestures, pages, settings |
| [4. How it works](docs/en/4-how-it-works.md) | How the parts work together |
| [5. Troubleshooting](docs/en/5-troubleshooting.md) | Getting back to a working device |
| [6. Adding a module](docs/en/6-modules.md) | Extending the project |
| [7. History](docs/en/7-history.md) | What was tried, kept and dropped, and why |

```
install.sh     one-command installation
pi/            service and web pages installed on the Pi
rp2040/        display and power program, ready-to-copy .uf2 file
materiel/      schematic and connection list
tests/         checks and emulated RP2040
docs/          guides in French and English
```

## Validation status

| Part | On the real device | On the test bench |
|---|:---:|:---:|
| Power-on, knob shutdown, full cut-off | ✅ | ✅ |
| Display, knob, settings, RP2040 update | ✅ | ✅ |
| Web interface, KVM with a real PC | ✅ | ✅ |
| Uploading and attaching ISO images | Partial | ✅ |
| Virtual USB stick | ✅ | ✅ |
| Update from the device | To confirm | ✅ |
| Settings backup | To confirm | ✅ |
| Lending the storage to the PC, Wi-Fi access point | To confirm | ✅ |
| `.uf2` file on a brand-new RP2040 | To confirm | ✅ |
| `install.sh` on a fresh PiKVM card | To confirm | ✅ |
| Battery tracking, saving mode | To confirm | ✅ |
| Charging while in use | To confirm | – |

## License

Code under [GPL-3.0](LICENSE). MicroPython is under the [MIT license](rp2040/LICENCE-micropython.txt), the Spleen font under [BSD-2](rp2040/polices/LICENCE). PiKVM is an independent project: this repository is not affiliated with it.

All earlier content (relay versions, Portable OS RC1 to RC13.2, experiments) is kept in the [`archive/avant-refonte`](../../tree/archive/avant-refonte) branch.
