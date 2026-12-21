import http.client
import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from readonly_preview import Handler


class Preview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.thread.join()
        cls.server.server_close()

    def request(self, method, path):
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port)
        conn.request(method, path)
        response = conn.getresponse()
        body = response.read()
        conn.close()
        return response.status, body

    def test_readonly_and_unavailable(self):
        status, body = self.request("GET", "/api/status")
        self.assertEqual(status, 200)
        self.assertTrue(all(x["value"] is None for x in json.loads(body)["metrics"].values()))
        self.assertEqual(self.request("POST", "/api/status")[0], 501)
        self.assertEqual(self.request("GET", "/api/poweroff")[0], 404)
        for path in ("/", "/ui.js", "/style.css"):
            self.assertEqual(self.request("GET", path)[0], 200)
