# 2. Installation

[← Hardware](1-hardware.md) · [Home](../../README.en.md) · [Usage →](3-usage.md) · [Français](../fr/2-installation.md)

Allow about 30 minutes, including PiKVM's first boot.

## 1. Prepare the microSD card

1. Download the **DIY PiKVM V2 image for Raspberry Pi Zero 2 W, HDMI-CSI** from the [official PiKVM page](https://docs.pikvm.org/flashing_os/).
2. Write it with Raspberry Pi Imager, **without applying any customisation**.
3. Open the card's first partition. In `pikvm.txt`, add your Wi-Fi **without removing** the `FIRST_BOOT=1` line:

```
FIRST_BOOT=1
WIFI_ESSID='network-name'
WIFI_PASSWD='password'
```

The Pi Zero 2 W only sees 2.4 GHz networks. Other options: [PiKVM documentation](https://docs.pikvm.org/on_boot_config).

## 2. Prepare the RP2040

Needed only once, on a new board. Later updates go through the web page.

> [!IMPORTANT]
> **Disconnect the battery and the Pi.** The RP2040's USB feeds the same 5 V line as everything else. Programming it before soldering is easiest.

1. Download [`pikvm-portable-rp2040.uf2`](../../rp2040/pikvm-portable-rp2040.uf2) ("Download raw file" button).
2. Hold the RP2040's **BOOT** button, plug it into a computer over USB, then release. An `RPI-RP2` drive appears.
3. Copy the file onto it. The drive disappears: done.

This file contains MicroPython, the loader and the display program.

## 3. Install on the Pi

1. Put the card in the Pi and switch on. The first boot takes several minutes and the Pi may restart by itself. Until the installation is done, the display shows « Démarrage du PiKVM » (starting), then « Liaison perdue » (link lost). **Do not switch off.**
2. Find the Pi's address in your router, then connect over SSH (default password: `root`):

```
ssh root@PI-ADDRESS
```

3. Run the installation:

```
curl -fsSL https://raw.githubusercontent.com/BakaPute/pikvm-portable/main/install.sh | bash
```

The Pi restarts by itself at the end. The display then shows the time, address and battery.

<details>
<summary>What the script does</summary>

- It checks that this is a PiKVM on a Raspberry Pi Zero 2 W, and downloads this repository.
- It installs the web pages in `/usr/share/kvmd/extras/` and the `portable-api` service.
- It frees the Pi's serial port for the RP2040 and enables the shutdown-done signal on GPIO17. Original files are kept as `/boot/*.avant-portable`.
- It returns the system to read-only. If installing the pages fails, the previous state is restored.

</details>

## 4. First settings

1. Open `https://PI-ADDRESS/` (default login: `admin` / `admin`). The certificate is created by the Pi, so the browser shows a warning.
2. **Change the passwords**: the web one in **Réglages > PiKVM** (Settings), and root's with `rw`, `passwd`, then `ro` over SSH.
3. Check the shutdown: hold the knob for 3 s and release. Everything must switch off.
4. Optional: in **ISO**, the **Préparer** (prepare) button makes it possible to lend the whole storage to the PC. **It erases the images and the virtual USB stick already stored.**

To try the KVM, connect the PC over HDMI and USB, then open the **KVM** page.

## Updating

In **Réglages > PiKVM > Mise à jour** (Settings > PiKVM > Update), or on the display in **Système > Mise à jour**. The Pi compares its version with this repository, downloads the new one and installs it, display program included. If it fails, the previous version is restored.

Running the command from step 3 again does the same by hand. The display must then be updated in **Réglages > Écran** (Settings > Display).

## Backing up the settings

**Réglages > PiKVM > Sauvegarde des réglages** (Settings > PiKVM > Settings backup) downloads a file with the module and display settings, shortcuts, the Pi's name, the battery history, and the Wi-Fi if you give the file a password. It is then encrypted.

After reinstalling, **Choisir un fichier** (choose a file) in the same place restores whatever you tick. Wi-Fi networks the Pi already knows are left alone. The web page password, ISO images and the USB stick's content are not in the file.

## Removing everything

```
curl -fsSL https://raw.githubusercontent.com/BakaPute/pikvm-portable/main/install.sh | bash -s retirer
```

PiKVM returns to its original interface. Wi-Fi networks, images and saved settings stay. Without this software the knob can no longer shut the Pi down cleanly: stop it with `poweroff`, then use the confirmation on the display to cut the power.
