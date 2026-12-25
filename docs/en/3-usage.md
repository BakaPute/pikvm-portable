# 3. Usage

[← Installation](2-installation.md) · [Home](../../README.en.md) · [How it works →](4-how-it-works.md) · [Français](../fr/3-utilisation.md)

## The knob

| Gesture | Effect |
|---|---|
| Press for about 2 s while off | Switch on |
| Turn / click | Move / open, confirm |
| Press for 0.5 s | Back. In a setting: cancel |
| Press for 3 s, then release | Switch off |
| Press and turn | Home: brightness. List: jump 4 rows. Text entry: change character set |

When the display is dimmed or off, the first gesture only wakes it. In text entry, a 0.5 s press deletes a letter.

## The display

<img src="../images/ecran-pages.png" alt="Display pages">

| Page | Content |
|---|---|
| Accueil (home) | Time, address, network, CPU |
| Wi-Fi | QR codes, networks, password entry, access point |
| Images ISO | Attach, eject, move, rename, delete, recent images, virtual USB stick, lending the storage |
| KVM | The knob drives the PC, send keys, keep-awake |
| Batterie (battery) | Charge, voltage, battery life, saving mode, alert, automatic shutdown |
| Système (system) | CPU, memory, temperature, restarts, update |
| Écran (display) | Brightness, sleep, knob direction, LED, visible pages |

The home page stays on screen. **A click opens the other pages**, turning then moves between them, and another click opens the page's menu. After 10 seconds without a gesture the display returns home: the countdown shows in the top bar, left of the Wi-Fi signal. It does not run inside menus. A 0.5 s press goes back at once. Set the delay in **Réglages > Écran** (Settings > Display), or on the display in **Écran > Retour accueil** (return home).

Page order is set in **Réglages > Écran** (Settings > Display), which also shows the display live and lets you control it.

<img src="../images/web-ecran.png" alt="Display settings in the web page">

## The web page

<img src="../images/web-accueil.png" alt="Web home page">

The menu on the left opens each module. A module stays open in the background until you close it with its cross. On a phone, the menu moves to the bottom.

## The KVM

**On a computer**, click the picture and use your keyboard and mouse. Full screen also passes Alt+Tab and the Windows key, if the browser allows it.

**On a phone**, the picture becomes a touchpad:

| Gesture | Effect |
|---|---|
| Drag | Move the pointer |
| Tap / double tap | Click / double-click |
| Tap, then drag | Hold the click |
| Long press, or quick two-finger tap | Right click |
| Two fingers | Scroll |
| Pinch | Zoom, the picture follows the pointer |

The tools:

- **Touches** (keys): phone keyboard, Ctrl, Alt, arrows, F1 to F12. One tap on Ctrl applies to the next key, two taps hold it.
- **Raccourcis** (shortcuts): Windows and Linux combinations, your own shortcuts, and **Entrer dans le BIOS** (enter the BIOS), which repeats a key while the PC starts.
- **Texte** (text): types pasted text on the PC. Choose the PC's keyboard layout: a BIOS almost always uses US English.
- **ISO**: attach or eject an image without leaving the page, with your folders and recent images.
- **Clé USB** (USB stick): exchanges files with the PC, see [below](#the-virtual-usb-stick).
- **Options**: quality, mouse type, speed, keyboard and mouse repair.

If the PC's display is not 16:9, the black bars are removed and the mouse goes exactly from edge to edge. If detection gets it wrong, choose the format in **Options > Format de l'écran du PC** (PC display format).

If the pointer does not move in a BIOS, set **Options > Type de souris** (mouse type) to Relative, when offered.

## ISO images

<img src="../images/web-iso.png" alt="Image manager">

- **Upload** (Envoyer): drop files onto the page. An interrupted upload resumes where it stopped.
- **Attach** (Brancher): the PC sees a CD drive or a USB drive and can boot from it.
- **Lend the whole storage** (Prêter tout le stockage au PC): the PC sees it as a drive and copies large images to it. To finish, eject the drive from the PC: the Pi takes over again.

## The virtual USB stick

<img src="../images/web-cle.png" alt="Virtual USB stick attached to the PC">

It passes files between your device and the controlled PC while the KVM and an ISO image stay in service.

1. **Clé USB** page, **Créer la clé** (create): choose a size. The first time, the KVM drops for a few seconds and you may have to log in again.
2. **Upload** your files, then **Brancher au PC** (attach): a "PIKVM" drive appears on the PC.
3. Whatever the PC copies to it shows on the page a few seconds after the copy ends. **Download** it (Télécharger) without detaching anything.
4. To finish, eject the drive from the PC, or press **Débrancher** (detach).

While the stick is attached, only the PC can change it. If you upload a file then, the page offers to detach it for the upload and attaches it again afterwards.

FAT32 is readable everywhere but limited to 4 GB per file. Choose exFAT for larger files. The display can also create, attach and detach the stick, in **Images ISO > Clé USB**.

## Wi-Fi

With no known network around, turn on **Point d'accès** (access point) from the display's Wi-Fi page. A QR code lets you join the Pi, and the web page is at `https://192.168.50.1/`. Stop the access point from the display, the web, or by restarting.

To show the QR codes, Wi-Fi passwords are kept in clear text in a file readable only by root. Turn this off in **Réglages > Wi-Fi**.

## The battery

<img src="../images/web-batterie.png" alt="Battery tracking">

- **Battery life of one charge** (Autonomie d'une charge): worked out from your real use, once 15% of the battery has been used. It gets more accurate over time.
- **Consumption** (Consommation): estimated. The gauge measures charge and voltage, not current. Enter your battery's capacity in **Réglages > Batterie** (Settings > Battery) so the watts are right.
- **By use** (Selon l'usage): compares idle, KVM open and saving mode.
- **Alerts**: at 20% on the display and the web page, and when the battery is charged.
- **Saving mode** (Mode économie): automatic at 15%, or chosen on the page or the display. It slows the CPU, limits video to 15 frames per second, puts Wi-Fi in power saving and turns the display off after 30 s. Everything returns to normal afterwards.

The curve covers 7 days. If you change the battery, clear the history.

## The LED

The RP2040's LED can follow the battery, CPU, temperature, Wi-Fi or attached image, keep a fixed colour, or obey a small Python script written in **Réglages > Écran**. If red shows as green, enable **Échanger rouge et vert** (swap red and green).

## Switching off

Shutdown always goes through Linux, then the power is cut. If an image is attached to the PC, the display first offers to eject it. At 4% battery **and** under 3.5 V for 90 s, while not charging, the device switches itself off. The threshold is adjustable.
