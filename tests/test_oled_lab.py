from contextlib import closing
from http.client import HTTPConnection
from io import BytesIO
import threading
import unittest
from http.server import ThreadingHTTPServer

from PIL import Image
from oled_lab import Handler, image_for, navigate, pack_pages, unpack_pages


class OLEDLab(unittest.TestCase):
    def test_encoder_navigation_and_mirror(self):
        state = ("main", 0)
        for event in ("press", "left", "press"):
            state = navigate(*state, event)
        self.assertEqual(state, ("qr", 2))
        qr = image_for(*state)
        self.assertEqual(qr.size, (128, 64))
        self.assertEqual(len(pack_pages(qr)), 1024)
        self.assertEqual(unpack_pages(pack_pages(qr)).tobytes(), qr.tobytes())
        self.assertNotEqual(pack_pages(qr), pack_pages(image_for("main", 0)))
        self.assertEqual(navigate(*state, "back"), ("menu", 2))

    def test_dashboard_returns_the_full_qr_frame(self):
        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever)
            thread.start()
            try:
                client = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                with closing(client):
                    client.request("GET", "/?page=menu&pick=2&event=press")
                    response = client.getresponse()
                    self.assertEqual(response.status, 200)
                    self.assertIn(b"/oled.png?page=qr&amp;pick=2", response.read())
                    client.request("GET", "/oled.png?page=qr&pick=2")
                    response = client.getresponse()
                    self.assertEqual(response.status, 200)
                    mirror = Image.open(BytesIO(response.read())).convert("1")
                    self.assertEqual(mirror.tobytes(), image_for("qr", 2).tobytes())
            finally:
                server.shutdown()
                thread.join()
