"""Loopback-only OLED dashboard simulator. No GPIO, I2C, Wi-Fi or UART."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
import sys
from urllib.parse import parse_qs, urlsplit

from PIL import Image
import qrcode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from pikvm_oled_ui import render_list, render_qr, render_status

WIDTH, HEIGHT = 128, 64
MENU = (("main", "Accueil", "monitor"), ("battery", "Batterie", "battery"),
        ("qr", "Wi-Fi / QR", "wifi"))
SSID = "PiKVM-Simulation"
PAYLOAD = f"WIFI:T:nopass;S:{SSID};;"
FIXTURE = {"percent": 53, "voltage": 3.84, "ssid": SSID, "ip": "192.0.2.10"}


def navigate(page, selection, event):
    if page == "menu":
        if event == "left":
            return page, (selection - 1) % len(MENU)
        if event == "right":
            return page, (selection + 1) % len(MENU)
        if event == "press":
            return MENU[selection][0], selection
    elif event == "press":
        return "menu", selection
    if event == "back":
        return ("main" if page == "menu" else "menu"), selection
    return page, selection


def image_for(page, selection):
    if page == "menu":
        items = [{"name": title, "icon": icon} for _, title, icon in MENU]
        return render_list("Menu", items, selection, {}, "Tourner / appuyer").image
    if page == "qr":
        code = qrcode.QRCode(box_size=1, border=0)
        code.add_data(PAYLOAD)
        return render_qr(code.make_image().get_image().convert("1"), SSID, {}).image
    return render_status(page, FIXTURE, {}).image


def pack_pages(image):
    """SSD1306 vertical byte layout, eight pages of 128 columns."""
    pixels = image.load()
    return bytes(sum(bool(pixels[x, y + bit]) << bit for bit in range(8))
                 for y in range(0, HEIGHT, 8) for x in range(WIDTH))


def unpack_pages(frame):
    if len(frame) != WIDTH * HEIGHT // 8:
        raise ValueError("Invalid SSD1306 frame size")
    image = Image.new("1", (WIDTH, HEIGHT))
    for offset, value in enumerate(frame):
        x, y = offset % WIDTH, offset // WIDTH * 8
        for bit in range(8):
            image.putpixel((x, y + bit), 255 if value & (1 << bit) else 0)
    return image


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        page = query.get("page", ["main"])[0]
        pick = query.get("pick", ["0"])[0]
        if page not in ("menu", *(item[0] for item in MENU)) or pick not in ("0", "1", "2"):
            self.send_error(400)
            return
        page, selection = navigate(page, int(pick), query.get("event", [""])[0])
        if url.path == "/oled.png":
            output = BytesIO()
            unpack_pages(pack_pages(image_for(page, selection))).save(output, "PNG")
            data, kind = output.getvalue(), "image/png"
        elif url.path == "/style.css":
            data = (ROOT / "web/extras/portable-os/style.css").read_bytes()
            kind = "text/css"
        elif url.path == "/":
            state = f"page={page}&amp;pick={selection}"
            controls = "".join(f'<a class="button" href="?{state}&amp;event={event}">{label}</a> '
                               for event, label in (("left", "Gauche"), ("right", "Droite"),
                                                    ("press", "Appuyer"), ("back", "Retour")))
            data = f"""<!doctype html><html lang="fr"><meta charset="utf-8">
<title>Portable OS · miroir OLED simulé</title><link rel="stylesheet" href="/style.css">
<main><h1>Portable OS</h1><section class="metric"><h2>Miroir OLED simulé</h2>
<img src="/oled.png?{state}" alt="Trame SSD1306 simulée" width="384" height="192"
style="image-rendering:pixelated;max-width:100%;height:auto">
<p>{controls}</p><small>Batterie, écran et réseau de démonstration</small></section></main>
</html>""".encode()
            kind = "text/html; charset=utf-8"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8770), Handler).serve_forever()
