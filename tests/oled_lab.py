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
        ("system", "Système", "system"), ("network", "Wi-Fi", "wifi"),
        ("usb", "Stockage", "usb"), ("transfer", "Transfert", "usb"),
        ("qr", "Wi-Fi / QR", "wifi"))
SSID = "PiKVM-Simulation"
PAYLOAD = f"WIFI:T:nopass;S:{SSID};;"
FIXTURE = {"percent": 53, "voltage": 3.84, "ssid": SSID, "ip": "192.0.2.10",
           "cpu": 18, "ram": 42, "temperature": 42, "state": "importing",
           "current": "image-demo.iso", "drives": {"0": {"known": True, "attached": False}}}


def navigate(page, selection, event):
    if page == "menu":
        if event == "left":
            return page, (selection - 1) % len(MENU)
        if event == "right":
            return page, (selection + 1) % len(MENU)
        if event == "press":
            return MENU[selection][0], selection
    elif event == "press":
        return "menu", next((i for i, item in enumerate(MENU) if item[0] == page), selection)
    elif event in ("left", "right"):
        index = next((i for i, item in enumerate(MENU) if item[0] == page), 0)
        index = (index + (1 if event == "right" else -1)) % len(MENU)
        return MENU[index][0], index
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
        if page not in ("menu", *(item[0] for item in MENU)) or pick not in tuple(map(str, range(len(MENU)))):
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
            data = f"""<!doctype html><html lang="fr"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Portable OS · aperçu</title><link rel="stylesheet" href="/style.css">
<style>body{{margin:0;background:#0a101d;color:#edf4ff;font:15px system-ui}}main{{max-width:1300px;margin:auto;padding:28px}}nav,.controls{{display:flex;gap:12px;flex-wrap:wrap}}a{{color:#8edbff}}.layout{{display:grid;grid-template-columns:2fr 1fr;gap:24px;margin-top:24px}}.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}}.box,.panel{{background:#141f30;border:1px solid #293a52;border-radius:16px;padding:20px}}.box strong{{display:block;font-size:23px;margin:12px 0}}small{{color:#a7b9cd}}.controls a{{padding:10px;border:1px solid #55718b;border-radius:8px}}@media(max-width:850px){{.layout{{grid-template-columns:1fr}}.grid{{grid-template-columns:repeat(2,1fr)}}}}@media(max-width:480px){{.grid{{grid-template-columns:1fr}}}}</style>
<main><header><p>PORTABLE OS · RC13.2</p><h1>Vue d’ensemble</h1><p>Mode démonstration · toutes les mesures sont simulées</p></header>
<nav><a href="#accueil">Accueil</a><a href="#oled">Écran OLED</a><a href="#disponibilite">Fonctions à venir</a></nav>
<div class="layout"><div id="accueil"><div class="grid">
<section class="box">PiKVM<strong>Actif</strong><small>État simulé</small></section>
<section class="box">RP2040<strong>Connecté</strong><small>Liaison simulée</small></section>
<section class="box">Batterie<strong>53 %</strong><small>3,84 V · valeur simulée</small></section>
<section class="box">Stockage<strong>Disponible</strong><small>Lecteur fictif</small></section>
<section class="box">Réseau<strong>PiKVM-Simulation</strong><small>Wi-Fi fictif</small></section>
<section class="box">Vidéo<strong>Indisponible</strong><small>Source non connectée à l’aperçu</small></section>
</div><section class="panel" id="disponibilite"><h2>Fonctions à venir</h2><p>Console KVM, ISO, partage, réseau et utilisateurs · indisponibles dans cet aperçu.</p></section></div>
<section class="panel" id="oled"><h2>Écran OLED simulé</h2><p>128 × 64 · flèches gauche et droite, Entrée et Échap</p>
<img src="/oled.png?{state}" alt="Trame SSD1306 simulée" width="384" height="192"
style="image-rendering:pixelated;max-width:100%;height:auto">
<p class="controls">{controls}</p><small>Les commandes simulent l’encodeur.</small></section></div></main>
<script>document.addEventListener('keydown',function(e){{const actions={{ArrowLeft:'left',ArrowRight:'right',Enter:'press',Escape:'back'}};if(actions[e.key]){{e.preventDefault();const p=new URLSearchParams(location.search);p.set('event',actions[e.key]);location.search=p.toString()}}}});</script>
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
