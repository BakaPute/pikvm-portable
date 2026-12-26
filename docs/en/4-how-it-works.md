# 4. How it works

[← Usage](3-usage.md) · [Home](../../README.en.md) · [Troubleshooting →](5-troubleshooting.md) · [Français](../fr/4-fonctionnement.md)

## Overview

```mermaid
flowchart TB
  subgraph Browser
    W[Web pages]
  end
  subgraph Pi[Pi Zero 2 W, PiKVM]
    N[nginx + PiKVM login]
    K[kvmd: keyboard, mouse, video, images]
    A[portable-api: display, Wi-Fi, ISO, settings]
  end
  subgraph RP[RP2040-Zero]
    R[MicroPython: display, knob, LED, power hold]
  end
  W <--> N
  N <--> K
  N <--> A
  A <--> K
  A <-->|serial 115200 baud| R
```

PiKVM itself is not modified. Everything is added through its extension points (`/usr/share/kvmd/extras/`), one service and a theme.

## Power

| Step | What happens |
|---|---|
| Press | BTN goes to 0 V, D1 pulls GATE_PWR down, the AO3401s conduct |
| Start | `main.py` drives GP2 high in its very first line, Q2 takes over |
| Shutdown request | The Pi checks the disks and the attached image, ejects if needed, sends `ARM32`, then runs `poweroff` |
| End of Linux | The kernel (`gpio-poweroff`) signals on GPIO17: 100 ms high, 100 ms low, then high |
| Cut-off | The RP2040 drives GP2 low only if it was armed less than 120 s ago, the sequence is complete and the button is released |

A failure or a timeout never cuts the power. One deliberate exception: if the Pi no longer answers, a 3 s press offers to cut the power after confirmation on the display.

**Rule to remember: never reset the RP2040 while the Pi is running**, unless you hold the button. GP2 would drop and everything would lose power at once.

## The RP2040 program

| File | Role |
|---|---|
| `rp2040/main.py` | Loader: takes over the power, picks the application, contains a fallback display (V3.2) |
| `rp2040/ecran_rp2040.py` | Application: display, menus, knob, LED, serial link |
| `rp2040/construire.py` | Adds the fonts, shrinks the application below 32 KB and checks that the result is the same program apart from names |
| `rp2040/faire_uf2.py` | Produces the `.uf2` file |

An application received over the serial link is checked with SHA-256, then tried. It becomes permanent after 15 s with a working link and display. Otherwise, the previous one returns on a later start.

The RP2040 draws everything itself, which makes the knob immediate. The Pi only sends data: pages, menus, values. The RP2040 knows nothing about individual modules.

### The serial link

A frame is `0x01`, content, 8 check characters, newline. Important messages carry a number and are repeated until acknowledged.

| Pi to RP2040 | | RP2040 to Pi | |
|---|---|---|---|
| `H` | Settings | `N` | Hello, version |
| `S` | Time, Wi-Fi, USB socket | `b` | Battery |
| `C` / `c` | Page order / content | `o` | Open a menu |
| `M` / `X` | Menu / to forget | `a` / `e` | Action / live value |
| `Q`, `V`, `T`, `B` | QR, text, message, waiting | `P` | Shutdown request |
| `W` | LED colour | `m` | Copy of the display |

The original text commands remain as well: `ARM32`, `CANCEL32`, `BEGIN32`, `DATA32`, `END32`, `RELOAD32`.

## The Pi service

`portable-api.service` runs `pi/api.py` and answers on `/run/portable/api.sock`, behind the PiKVM login.

| File | Role |
|---|---|
| `api.py` | Settings, Wi-Fi, access point, KVM shortcuts |
| `fichiers.py` | Listing, organising and resumable uploads, shared by the images and the stick |
| `iso.py`, `exfat.py` | Images, download from a link, lending the storage |
| `cle.py` | Virtual USB stick |
| `ecran.py`, `ecran_pages.py` | RP2040 link, shutdown, display pages |
| `maj.py` | Update from this repository, in a separate service |
| `suivi.py` | Battery tracking, alerts and saving mode |
| `sauvegarde.py` | Encrypted backup and restore of the settings |
| `voyant.py` | LED colours, user script isolated without privileges |
| `modules/` | KVM, ISO, USB stick, Battery, Wi-Fi and Settings web pages |
| `web/` | Menu, home page, shared components |

Storage belongs either to the Pi or to the PC, never both at once: a disk mounted on both sides would get corrupted.

The virtual USB stick is a fixed-size file (`.cle/cle.img`) in that storage, presented by PiKVM's second USB drive (`otg.devices.drives`). Detached, the Pi mounts it only for the length of an operation. Attached, only the PC writes to it: the Pi reads it again read-only, with a fresh mount, once the PC has stopped writing for two seconds.

## Where data lives

| Path | Content |
|---|---|
| `/etc/kvmd/portable.json` | Settings, shortcuts, Wi-Fi passwords for QR codes (root only) |
| `/etc/kvmd/portable-batterie.json` | Battery history, written every 30 minutes and before shutdown |
| `/etc/wpa_supplicant/wpa_supplicant-wlan0.conf` | Wi-Fi networks |
| `/var/lib/kvmd/msd` | ISO images and virtual USB stick |
| `/etc/kvmd/override.d/0101-portable-cle.yaml` | Enables the second USB drive, written when the stick is created |
| `/boot/config.txt`, `/boot/cmdline.txt` | Serial port and GPIO17. Originals: `*.avant-portable` |

## Saving resources

The service does nothing when nothing changes. It sleeps until the RP2040's next message, the next deadline or a gesture. While the display is off, its pages are no longer prepared. Settings stay in memory and are read again only if their file changes. The browser keeps the web pages and reloads them only after an update. The KVM page pauses the video after 30 minutes without activity.

The card is read-only. The service switches to writable only while saving, which protects it from power loss.

## Development

```
pip install littlefs-python==0.19.2 pyflakes pyyaml
bash tests/verifier.sh                  # everything GitHub checks
python3 rp2040/faire_uf2.py             # after changing the RP2040 program
cd tests/emulateur && npm install && python3 essai.py
```

The emulator runs the real MicroPython with a simulated display, gauge and knob.
