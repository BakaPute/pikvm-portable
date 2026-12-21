import http.client
import json
from pathlib import Path
import socket
import socketserver
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import readonly_preview as preview

SESSION = "synthetic-preview-session"


class AuthFixture(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path != "/auth/check":
            self.send_error(404)
            return
        accepted = self.headers.get("Cookie") == f"auth_token={SESSION}"
        self.send_response(200 if accepted or self.server.auth_disabled else 401)
        self.end_headers()

    def log_message(self, *args):
        pass


class SnapshotFixture(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(self.server.snapshot)


@unittest.skipUnless(hasattr(socketserver, "UnixStreamServer"), "Linux Unix sockets required")
class Preview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = Path(cls.enterClassContext(TemporaryDirectory()))
        auth_path = str(directory / "auth.sock")
        status_path = str(directory / "status.sock")

        class FixtureConnection(preview.share.UnixHTTPConnection):
            def connect(self):
                self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                self.sock.settimeout(self.timeout)
                self.sock.connect(auth_path)

        cls.enterClassContext(patch.object(preview.share, "UnixHTTPConnection", FixtureConnection))
        cls.enterClassContext(patch.object(preview, "STATUS_SOCKET", status_path))
        cls.auth = cls.start(socketserver.UnixStreamServer(auth_path, AuthFixture))
        cls.source = cls.start(socketserver.UnixStreamServer(status_path, SnapshotFixture))
        cls.server = cls.start(ThreadingHTTPServer(("127.0.0.1", 0), preview.Handler))

    @classmethod
    def start(cls, server):
        cls.enterClassContext(server)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join)
        cls.addClassCleanup(server.shutdown)
        return server

    def setUp(self):
        self.auth.auth_disabled = False
        self.source.snapshot = b'{"online":false}\n'

    def request(self, method, path, session=SESSION, headers=None):
        headers = dict(headers or {})
        if session is not None:
            headers["Cookie"] = f"auth_token={session}"
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        self.addCleanup(conn.close)
        conn.request(method, path, headers=headers)
        response = conn.getresponse()
        body = response.read()
        conn.close()
        return response.status, body

    def test_native_session_required(self):
        for path in ("/", "/api/status"):
            self.assertEqual(self.request("GET", path, session=None)[0], 401)
            self.assertEqual(self.request("GET", path, "synthetic-expired-session")[0], 401)
            self.assertEqual(self.request("GET", path, None, {"X-Portable-Delegation": "fixture"})[0], 401)
        self.auth.auth_disabled = True
        self.assertEqual(self.request("GET", "/api/status")[0], 503)

    def metrics(self):
        status, body = self.request("GET", "/api/status")
        self.assertEqual(status, 200)
        return json.loads(body)["metrics"]

    def test_snapshot_and_unavailable(self):
        self.source.snapshot = b'{"online":true,"soc":0,"mv":3741,"position":-2,"clicks":7}\n'
        metrics = self.metrics()
        self.assertEqual(metrics["Batterie"]["value"], 0)
        self.assertEqual(metrics["Tension"]["value"], 3741)
        self.assertEqual(metrics["Position"]["value"], -2)
        self.assertIsNone(metrics["CPU"]["value"])
        self.source.snapshot = b'{"online":true,"soc":-1,"mv":true}\n'
        self.assertTrue(all(x["value"] is None for x in self.metrics().values()))
        for snapshot in (b'{"online":false,"soc":99}\n', b'{"online":true', b'x' * 257):
            self.source.snapshot = snapshot
            self.assertTrue(all(x["value"] is None for x in self.metrics().values()))
        with patch.object(preview, "STATUS_SOCKET", preview.STATUS_SOCKET + ".absent"):
            self.assertTrue(all(x["value"] is None for x in self.metrics().values()))

    def test_route_allowlist(self):
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            self.assertEqual(self.request(method, "/api/status")[0], 501)
        for path in ("/api/poweroff", "/api/config", "/api/status?write=true"):
            self.assertEqual(self.request("GET", path)[0], 404)
        for path in ("/", "/ui.js", "/style.css"):
            self.assertEqual(self.request("GET", path)[0], 200)
