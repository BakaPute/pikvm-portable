"""Authenticated consultation preview for an isolated Linux environment."""
import importlib.machinery
import importlib.util
import json
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
loader = importlib.machinery.SourceFileLoader("preview_share", str(ROOT / "scripts/pikvm-share-api"))
spec = importlib.util.spec_from_loader(loader.name, loader)
share = importlib.util.module_from_spec(spec)
loader.exec_module(share)

STATUS_SOCKET = "/run/pikvm-v34/status.sock"
PAGE = """<!doctype html><html lang="fr"><meta charset="utf-8">
<title>Portable OS · consultation</title>
<link rel="stylesheet" href="./style.css">
<main><h1>Portable OS</h1><p>Consultation · environnement isolé</p>
<section class="stats" id="stats"></section></main>
<script type="module">
import {el} from './ui.js';
const out = document.querySelector('#stats');
async function update() {
 try {
  const r = await fetch('./api/status', {cache:'no-store', signal:AbortSignal.timeout(1000)});
  if ([401, 403].includes(r.status)) {
   out.textContent = 'Session PiKVM requise';
   return;
  }
  if (!r.ok) throw Error();
  const data = await r.json();
  out.replaceChildren(...Object.entries(data.metrics).map(([name, field]) =>
   el('section', {class:'metric'}, el('span', {class:'eyebrow'}, name),
     el('strong', {}, field.value === null ? 'Indisponible' : field.value + field.unit),
     el('small', {}, field.source))));
 } catch { out.textContent = 'Données indisponibles'; }
 setTimeout(update, 500);
}
update();
</script></html>""".encode()


def read_snapshot(path):
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
            conn.settimeout(0.25)
            conn.connect(path)
            with conn.makefile("rb") as stream:
                line = stream.readline(257)
        if len(line) > 256 or not line.endswith(b"\n"):
            return {}
        data = json.loads(line)
        if isinstance(data, dict) and data.get("online") is True:
            return data
    except (OSError, ValueError):
        pass
    return {}


def status(path, snapshot=None):
    if snapshot is None:
        snapshot = read_snapshot(path)
    metrics = {}
    for label, key, low, high, unit in (
        ("Batterie", "soc", 0, 100, " %"),
        ("Tension", "mv", 2000, 4350, " mV"),
        ("Position", "position", -(2**31), 2**31 - 1, ""),
        ("Clics", "clicks", 0, 2**31 - 1, ""),
    ):
        value = snapshot.get(key)
        if type(value) is not int or not low <= value <= high:
            value = None
        metrics[label] = {"value": value, "unit": unit,
                          "source": "Pont APP32" if value is not None else "Mesure indisponible"}
    for label in ("CPU", "Mémoire", "Température", "Services"):
        metrics[label] = {"value": None, "unit": "", "source": "Aucune source configurée"}
    return {"metrics": metrics}


class Handler(BaseHTTPRequestHandler):
    page = PAGE
    login_redirect = False
    assets = {
        "/style.css": ("web/extras/portable-os/style.css", "text/css"),
        "/ui.js": ("web/extras/portable-os/core/ui.js", "text/javascript"),
    }

    def metrics(self):
        return status(STATUS_SOCKET)

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path not in ("/", "/api/status") and self.path not in self.assets:
            self.send_error(404)
            return
        try:
            # Only native sessions. Never consume a client-supplied delegation header.
            share.authenticate({"Cookie": self.headers.get("Cookie", "")})
        except share.ShareError as error:
            if self.login_redirect and self.path == "/" and error.status == 401:
                self.send_response(302)
                self.send_header("Location", "/login/")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return
            self.send_error(error.status)
            return
        except (OSError, share.http.client.HTTPException):
            self.send_error(503)
            return

        if self.path == "/api/status":
            data, kind = json.dumps(self.metrics()).encode(), "application/json"
        elif self.path == "/":
            data, kind = self.page, "text/html; charset=utf-8"
        else:
            asset, kind = self.assets[self.path]
            data = (ROOT / asset).read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8769), Handler).serve_forever()
