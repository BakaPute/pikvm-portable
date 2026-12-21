"""Run the upstream nginx server routes with an additive consultation location."""
import asyncio
from contextlib import contextmanager
import json
from http.server import ThreadingHTTPServer
import os
from pathlib import Path
import socket
import subprocess
import threading
from unittest.mock import patch
from urllib.parse import urljoin

from aiohttp import ClientSession, CookieJar
import readonly_preview as preview

PREFIX = "/extras/portable-readonly/"


@contextmanager
def consultation(kvmd_socket, status_socket):
    class LocalConnection(preview.share.UnixHTTPConnection):
        def connect(self):
            self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            self.sock.settimeout(self.timeout)
            self.sock.connect(str(kvmd_socket))

    with patch.object(preview.share, "UnixHTTPConnection", LocalConnection), patch.object(
            preview, "STATUS_SOCKET", str(status_socket)), ThreadingHTTPServer(
                ("127.0.0.1", 0), preview.Handler) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            thread.join()


@contextmanager
def nginx(source, root, native_port, preview_port, tls=False):
    # Keep upstream location rules. Relocate package paths into the checkout
    # and direct hardware upstreams to the isolated HTTP fixture.
    upstream = source / "configs/nginx"
    native = (upstream / "kvmd.ctx-server.conf").read_text()
    (root / "user.css").touch()
    (root / "native.conf").write_text(native.replace("/etc/kvmd/nginx", str(upstream))
                                      .replace("/usr/share/kvmd/web", str(source / "web"))
                                      .replace("/etc/kvmd/web.css", str(root / "user.css")))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    fragment = Path(__file__).parent / "fixtures/readonly-preview.nginx.conf"
    config = root / "nginx.conf"
    tls_config = f"""
        ssl_certificate {root / 'server.pem'};
        ssl_certificate_key {root / 'server.key'};
        ssl_protocols TLSv1.2 TLSv1.3;
    """ if tls else ""
    scheme = "https" if tls else "http"
    listen = f"127.0.0.1:{port} ssl" if tls else f"127.0.0.1:{port}"
    config.write_text(f"""
pid nginx.pid;
error_log stderr warn;
events {{}}
http {{
    access_log off;
    include /etc/nginx/mime.types;
    upstream kvmd {{ server 127.0.0.1:{native_port}; }}
    upstream janus-ws {{ server 127.0.0.1:{native_port}; }}
    upstream ustreamer {{ server 127.0.0.1:{native_port}; }}
    upstream media {{ server 127.0.0.1:{native_port}; }}
    upstream portable_readonly {{ server 127.0.0.1:{preview_port}; }}
    server {{
        listen {listen};
        {tls_config}
        include {root / 'native.conf'};
        include {fragment.resolve()};
    }}
}}
""")
    command = [os.getenv("NGINX_BINARY", "/usr/sbin/nginx"), "-p", str(root) + "/", "-c", str(config)]
    subprocess.run([*command, "-t"], check=True, timeout=10)
    with subprocess.Popen([*command, "-g", "daemon off;"]) as process:
        try:
            yield f"{scheme}://127.0.0.1:{port}"
        finally:
            if process.poll() is None:
                process.terminate()
            process.wait(timeout=10)


async def check_same_origin(source, root, kvmd_socket, native_port):
    status_socket = root / "status.sock"
    fresh_frame = b'{"online":true,"soc":0,"mv":3741,"position":-2,"clicks":7}\n'
    frame = fresh_frame

    def set_frame(value):
        nonlocal frame
        frame = value

    async def publish(reader, writer):
        writer.write(frame)
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    async with await asyncio.start_unix_server(publish, str(status_socket)):
        with consultation(kvmd_socket, status_socket) as preview_port, nginx(
                source, root, native_port, preview_port) as origin:
            async with ClientSession(cookie_jar=CookieJar(unsafe=True)) as client:
                for _ in range(50):
                    try:
                        _, _, login = await request(client, "GET", origin + "/login/")
                        break
                    except OSError:
                        await asyncio.sleep(.1)
                else:
                    raise AssertionError("nginx did not start")
                assert login == (source / "web/login/index.html").read_bytes()
                assert (await request(client, "GET", origin + "/", 302))[1]["Location"] == "/login"
                for suffix in ("", "api/status", "ui.js", "style.css"):
                    await request(client, "GET", origin + PREFIX + suffix, 401)

                await request(client, "POST", origin + "/api/auth/login", data={
                    "user": "admin", "passwd": "Synthetic-Replaced-2026!", "expire": "120"})
                await request(client, "GET", origin + "/api/auth/check")
                for path in ("/", "/kvm/"):
                    _, _, body = await request(client, "GET", origin + path)
                    assert body == (source / "web" / path.strip("/") / "index.html").read_bytes()
                await request(client, "GET", origin + "/api/msd")
                dashboard = origin + PREFIX
                _, _, page = await request(client, "GET", dashboard)
                for link in ("./ui.js", "./style.css", "./api/status"):
                    assert link.encode() in page
                    await request(client, "GET", urljoin(dashboard, link))
                endpoint = dashboard + "api/status"
                _, headers, body = await request(client, "GET", endpoint)
                metrics = json.loads(body)["metrics"]
                assert headers["Cache-Control"] == "no-store"
                assert metrics["Batterie"]["value"] == 0
                assert metrics["Tension"]["value"] == 3741
                assert metrics["Position"]["value"] == -2
                assert metrics["CPU"]["value"] is None
                for frame in (b'{"online":true}\n', b'{"online":true,"soc":-1,"mv":true}\n',
                              b'{"online":false,"soc":99}\n', b'{"online":true'):
                    _, _, body = await request(client, "GET", endpoint)
                    assert all(field["value"] is None for field in json.loads(body)["metrics"].values())
                for method in ("POST", "PUT", "DELETE", "PATCH"):
                    await request(client, method, endpoint, 405)
                for action in ("poweroff", "reboot", "settings"):
                    await request(client, "GET", dashboard + "api/" + action, 404)
                await request(client, "POST", origin + "/api/auth/logout")
                await request(client, "GET", endpoint, 401)
                await request(client, "GET", origin + "/login/")
        if os.getenv("PIKVM_TEST_TLS") == "1":
            from readonly_tls_browser import browser_home, check_browser
            home = browser_home(root)
            set_frame(fresh_frame)
            with consultation(kvmd_socket, status_socket) as preview_port, nginx(
                    source, root, native_port, preview_port, tls=True) as origin:
                await check_browser(origin, home, set_frame, fresh_frame)
    print("PASS same origin: upstream KVMD 4.213 login, index, KVM, API and logout via nginx")


async def request(client, method, url, expected=200, **kwargs):
    async with client.request(method, url, allow_redirects=False, **kwargs) as result:
        assert result.status == expected, (method, url, result.status, expected)
        return result.status, result.headers, await result.read()
