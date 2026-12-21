"""Local-only preview. No device access or production integration."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = b"""<!doctype html><html lang="fr"><meta charset="utf-8">
<title>Portable OS - consultation isolee</title>
<link rel="stylesheet" href="/style.css">
<main><h1>Portable OS</h1><p>Environnement isole - donnees du prototype indisponibles</p>
<section class="stats" id="stats"></section></main>
<script type="module">
import {el} from '/ui.js';
const out = document.querySelector('#stats');
try {
 const r = await fetch('/api/status', {cache:'no-store'});
 if (!r.ok) throw Error();
 const data = await r.json();
 for (const [name, field] of Object.entries(data.metrics)) {
   out.append(el('section', {class:'metric'}, el('span', {class:'eyebrow'}, name),
     el('strong', {}, field.value === null ? 'Indisponible' : String(field.value)),
     el('small', {}, field.source)));
 }
} catch { out.textContent = 'API indisponible'; }
</script></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        routes = {
            "/": (PAGE, "text/html; charset=utf-8"),
            "/style.css": ((ROOT / "web/extras/portable-os/style.css").read_bytes(), "text/css"),
            "/ui.js": ((ROOT / "web/extras/portable-os/core/ui.js").read_bytes(), "text/javascript"),
            "/api/status": (json.dumps({"metrics": {
                name: {"value": None, "source": "Non connecte au prototype"}
                for name in ("Batterie", "CPU", "Memoire", "Temperature", "Services")
            }}).encode(), "application/json"),
        }
        if self.path not in routes:
            self.send_error(404)
            return
        data, kind = routes[self.path]
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8769), Handler).serve_forever()
