"""Render RC13.2 for the RP2040 through the existing V3.4 UART owner."""
import base64
import hashlib
import json
import os
from pathlib import Path
import secrets
import select
import subprocess
import threading
import time

from pikvm_oled_ui import render_list, render_message, render_qr, render_status


PAGES = (("main", "Accueil", "monitor"), ("battery", "Batterie", "battery"),
         ("system", "Système", "system"), ("network", "Wi-Fi", "wifi"),
         ("usb", "Stockage", "usb"), ("transfer", "Transfert", "usb"),
         ("iso", "Images ISO", "folder"), ("qr", "Wi-Fi / QR", "wifi"))
TRANSFER = Path("/run/pikvm-usb-transfer-state.json")
FRAME = Path("/run/pikvm-oled/frame.json")


def pack_pages(image):
    """Same SSD1306 vertical byte layout as the OLED lab."""
    pixels = image.load()
    return bytes(sum(bool(pixels[x, y + bit]) << bit for bit in range(8))
                 for y in range(0, 64, 8) for x in range(128))


class Display:
    def __init__(self, frame):
        self.frame = frame
        self.page = "main"
        self.index = self.iso_index = 0
        self.iso_folder = ""
        self.iso_entries = []
        self.position = self.button = self.clicks = self.last = self.down = None
        self.due = self.next_frame = 0
        self.work = threading.Event()
        self.model = self.target = self.pending = None
        self.offset = 0
        self.ready = False
        self.awaiting = None
        self.received = b""
        self.acknowledged = False
        threading.Thread(target=self.render, daemon=True).start()

    def render(self):
        ssid = None
        wifi_due = 0
        iso_snapshot = None
        iso_due = 0
        while True:
            self.work.wait()
            self.work.clear()
            page, index, iso_index, folder, data = self.model
            try:
                now = time.monotonic()
                if now >= wifi_due:
                    wifi_due = now + 5
                    ssid = None
                    try:
                        result = subprocess.run(["iwgetid", "-r"], capture_output=True,
                                                text=True, timeout=.5, check=True)
                        ssid = result.stdout.strip() or None
                    except (OSError, subprocess.SubprocessError):
                        pass
                data["ssid"] = ssid
                if page == "menu":
                    items = [{"name": title, "icon": icon} for _, title, icon in PAGES]
                    surface = render_list("Menu", items, index, {}, "Tourner / appuyer")
                elif page == "iso":
                    try:
                        from pikvm_iso import Library
                        library = Library()
                        if now >= iso_due:
                            iso_due = now + 5
                            iso_snapshot = None
                            iso_snapshot = library.state()
                        entries = library.entries(iso_snapshot or {}, folder)
                        self.iso_entries = entries
                        icons = {"back": "back", "folder": "folder", "file": "disc"}
                        items = [{"name": entry["name"], "icon": icons[entry["kind"]]}
                                 for entry in entries]
                        surface = render_list("Images ISO", items, iso_index % max(1, len(items)), {})
                    except (OSError, RuntimeError):
                        self.iso_entries = []
                        surface = render_message("Images ISO", ["Indisponible"], {})
                elif page == "qr":
                    surface = self.qr(ssid)
                else:
                    if page == "usb":
                        files = list(Path("/sys/kernel/config/usb_gadget").glob(
                            "*/functions/mass_storage.*/lun.0/file"))
                        if len(files) == 1:
                            attached = bool(files[0].read_text().strip())
                            cdrom = files[0].with_name("cdrom").read_text().strip() == "1"
                            data["drives"] = {"0": {"known": True, "attached": attached, "cdrom": cdrom}}
                    if page == "transfer":
                        data.pop("percent", None)
                        data["message"] = "Données indisponibles"
                        try:
                            with TRANSFER.open("rb") as stream:
                                status = json.loads(stream.read(8192))
                            if 0 <= time.time() - status["timestamp"] <= 10:
                                data.update({key: status[key] for key in
                                             ("state", "percent", "current") if key in status})
                        except (OSError, ValueError, KeyError, TypeError):
                            pass
                    surface = render_status(page, data, {})
                image = surface.image.convert("1")
                self.target = (page, pack_pages(image), image.tobytes())
            except (OSError, ValueError, ImportError) as error:
                print(f"OLED RC13.2: rendu indisponible ({type(error).__name__})", flush=True)

    @staticmethod
    def qr(ssid):
        # A Wi-Fi password must never enter the exported framebuffer.
        if ssid:
            try:
                status = subprocess.run(["wpa_cli", "-i", "wlan0", "status"], capture_output=True,
                                        text=True, timeout=.5, check=True).stdout.splitlines()
                if {"wpa_state=COMPLETED", "key_mgmt=NONE", "ssid=" + ssid}.issubset(status):
                    from qrcode import QRCode
                    name = "".join("\\" + c if c in '\\;,:"' else c for c in ssid)
                    qr = QRCode(box_size=1, border=0)
                    qr.add_data(f"WIFI:T:nopass;S:{name};;")
                    return render_qr(qr.make_image().get_image().convert("1"), ssid, {})
            except (OSError, subprocess.SubprocessError, ImportError, ValueError):
                pass
        return render_message("QR Wi-Fi", ["Indisponible"], {})

    def short_press(self):
        if self.page == "menu":
            self.page = PAGES[self.index][0]
        elif self.page == "iso" and (entries := self.iso_entries):
            entry = entries[self.iso_index % len(entries)]
            if entry["kind"] == "back" and not self.iso_folder:
                self.page = "menu"
            elif entry["kind"] in ("folder", "back"):
                self.iso_folder, self.iso_index = entry["path"], 0
                self.iso_entries = []
        else:
            self.page = "menu"

    def navigate(self, now, position, button, clicks):
        fresh = self.last is not None and now - self.last < .5
        self.last = now
        if not fresh:
            self.down = None
        elif button and not self.button:
            self.down = now
        elif not button and self.button and self.down is not None:
            elapsed = now - self.down
            self.down = None
            if elapsed >= 2.2:
                pass  # Gesture reserved to the original V3.4 shutdown logic.
            elif elapsed >= .7:
                self.page = "main" if self.page == "menu" else "menu"
            else:
                self.short_press()
        elif not button and not self.button and clicks == self.clicks + 1:
            self.short_press()
        if fresh and position != self.position and not button:
            delta = position - self.position
            if self.page == "iso":
                self.iso_index += delta
            else:
                self.index = (self.index + delta) % len(PAGES)
                if self.page != "menu":
                    self.page = PAGES[self.index][0]
        self.position, self.button, self.clicks = position, button, clicks

    def relay(self, fd, args, fields):
        now = time.monotonic()
        mv, soc, position, clicks, button, live, *_ = map(int, fields)
        ip, cpu, temp, used, total, hint = args
        self.navigate(now, position, button, clicks)
        if live or hint.split("/")[-1] not in ("WAIT", "READY"):
            self.pending = None
            self.awaiting = None
            return
        if not self.ready:
            if now >= self.next_frame and not button:
                self.ready = self.exchange(fd, "OLEDCAP32", "OLEDYES32", .03)
                self.next_frame = now + (0 if self.ready else 10)
            if not self.ready:
                return
        if self.awaiting is not None:
            expected, deadline, page, raw = self.awaiting
            if self.acknowledged:
                self.awaiting = None
                self.publish(page, raw)
            elif now >= deadline:
                self.awaiting = None
                self.next_frame = now + 3
            else:
                return
        if now >= self.due:
            data = dict(ip=ip if ip != "Hors ligne" else None, cpu=cpu,
                        temperature=temp / 10 if temp != -400 else None,
                        ram=100 * used / total if total else None,
                        percent=soc if 0 <= soc <= 100 else None,
                        voltage=mv / 1000 if 2000 <= mv <= 4350 else None)
            self.model = (self.page, self.index, self.iso_index, self.iso_folder, data)
            self.work.set()
            self.due = now + .5
        if self.pending is None:
            if self.target is None or now < self.next_frame:
                return
            self.pending = self.target
            self.offset = 0
        page, packed, raw = self.pending
        seq = secrets.token_hex(4)
        if self.offset < len(packed):
            end = min(self.offset + 128, len(packed))
            batch = b"".join(self.frame(f"OLED32,{seq},{i},{packed[i:i+32].hex()}")
                             for i in range(self.offset, end, 32))
            if os.write(fd, batch) == len(batch):
                self.offset = end
            else:
                self.pending = None
            return
        self.pending = None
        self.next_frame = now + .15
        packet = self.frame(f"OLEDEND32,{seq},{hashlib.sha256(packed).hexdigest()}")
        if os.write(fd, packet) == len(packet):
            self.received = b""
            self.acknowledged = False
            self.awaiting = (self.frame(f"OLEDOK32,{seq}").rstrip(b"\n"), now + 2, page, raw)
        else:
            self.next_frame = now + 3

    def observe(self, chunk):
        if self.awaiting is not None and not self.acknowledged:
            *lines, self.received = (self.received + chunk).split(b"\n")
            self.acknowledged = self.awaiting[0] in lines
            self.received = self.received[-128:]

    def exchange(self, fd, op, reply, timeout, *args):
        seq = secrets.token_hex(4)
        packet = self.frame(",".join((op, seq, *args)))
        if os.write(fd, packet) != len(packet):
            return False
        expected = self.frame(f"{reply},{seq}").rstrip(b"\n")
        end = time.monotonic() + timeout
        received = b""
        while (remaining := end - time.monotonic()) > 0 and select.select([fd], [], [], remaining)[0]:
            received += os.read(fd, 256)
            if expected in received.split(b"\n")[:-1]:
                return True
        return False

    def publish(self, page, raw):
        frame_id = hashlib.sha256(raw).hexdigest()
        FRAME.parent.mkdir(mode=0o700, exist_ok=True)
        temporary = FRAME.with_name(".app32-frame.tmp")
        data = dict(width=128, height=64, format="1bpp-msb", id=frame_id, pixel_id=frame_id,
                    source="menu" if page == "menu" else "status", context={"screen": page},
                    pixels=base64.b64encode(raw).decode("ascii"), monotonic=time.monotonic())
        temporary.write_text(json.dumps(data), encoding="utf-8")
        temporary.replace(FRAME)
