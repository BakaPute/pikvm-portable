"""Chromium checks for the isolated KVMD/nginx fixture."""
import asyncio
import os
import subprocess

from playwright.async_api import async_playwright, expect

from readonly_same_origin import PREFIX


def browser_home(root):
    """Create short-lived test certificates and trust the CA in this profile."""
    home = root / "chromium-home"
    database = home / ".pki/nssdb"
    database.mkdir(parents=True)

    def run(*command):
        subprocess.run(command, cwd=root, check=True, capture_output=True, timeout=15)

    run("openssl", "req", "-x509", "-newkey", "rsa:2048", "-noenc",
        "-keyout", "ca.key", "-out", "ca.pem", "-days", "1",
        "-subj", "/CN=Portable OS isolated test CA",
        "-addext", "basicConstraints=critical,CA:TRUE,pathlen:0",
        "-addext", "keyUsage=critical,keyCertSign,cRLSign")
    run("openssl", "req", "-new", "-newkey", "rsa:2048", "-noenc",
        "-keyout", "server.key", "-out", "server.csr", "-subj", "/CN=127.0.0.1")
    (root / "server.ext").write_text(
        "subjectAltName=IP:127.0.0.1\nbasicConstraints=critical,CA:FALSE\nextendedKeyUsage=serverAuth\n")
    run("openssl", "x509", "-req", "-in", "server.csr", "-CA", "ca.pem", "-CAkey", "ca.key",
        "-CAcreateserial", "-out", "server.pem", "-days", "1", "-extfile", "server.ext")
    run("certutil", "-N", "--empty-password", "-d", f"sql:{database}")
    run("certutil", "-A", "-d", f"sql:{database}", "-n", "Portable OS isolated test CA",
        "-t", "C,,", "-i", "ca.pem")
    return home


async def fetch_status(page, path, method="GET"):
    return await page.evaluate("""async ([path, method]) => {
        const reply = await fetch(path, {method, cache: 'no-store'});
        return reply.status;
    }""", [path, method])


async def check_browser(origin, home, set_frame, fresh_frame):
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(env={
            **os.environ, "HOME": str(home), "XDG_DATA_HOME": str(home / ".local/share"),
        })
        try:
            await check_session(browser, origin, set_frame, fresh_frame)
            await check_expiry(browser, origin)
            print(f"PASS Chromium {browser.version} TLS: native login, assets, dashboard, logout and expiry")
        finally:
            await browser.close()


async def check_session(browser, origin, set_frame, fresh_frame):
    context = await browser.new_context()
    try:
        page = await context.new_page()
        endpoint = PREFIX + "api/status"
        assets = {}
        page.on("response", lambda response: assets.update({response.url: response.status}))
        for _ in range(50):
            try:
                reply = await page.goto(origin + "/login/")
                break
            except Exception as error:
                if "ERR_CONNECTION_REFUSED" not in str(error):
                    raise
                await asyncio.sleep(.1)
        else:
            raise AssertionError("TLS listener did not start")
        assert reply.status == 200
        tls = await reply.security_details()
        assert tls["protocol"] in ("TLS 1.2", "TLS 1.3"), tls
        assert tls["issuer"] == "Portable OS isolated test CA", tls
        await expect(page).to_have_title("PiKVM Login")
        assert assets[origin + "/share/js/login/main.js"] == 200
        assert assets[origin + "/share/css/login/login.css"] == 200
        assert (await page.goto(origin + PREFIX)).status == 401
        assert await fetch_status(page, endpoint) == 401
        await page.goto(origin + "/login/")
        await page.locator("#user-input").fill("admin")
        await page.locator("#passwd-input").fill("Synthetic-Replaced-2026!")
        async with page.expect_response(origin + "/api/auth/login") as login:
            await page.locator("#login-button").click()
        assert (await login.value).status == 200
        await page.wait_for_url(origin + "/")
        assert await fetch_status(page, "/api/auth/check") == 200
        assert (await page.goto(origin + "/kvm/")).status == 200
        await expect(page).to_have_title("PiKVM Session")
        assert assets[origin + "/share/js/kvm/main.js"] == 200
        assert assets[origin + "/share/css/kvm/stream.css"] == 200
        assert (await page.goto(origin + PREFIX)).status == 200
        assert assets[origin + PREFIX + "style.css"] == 200
        assert assets[origin + PREFIX + "ui.js"] == 200
        metrics = page.locator("#stats .metric")
        battery = metrics.filter(has_text="Batterie").locator("strong")
        await expect(battery).to_have_text("0 %")
        await expect(metrics.filter(has_text="Tension").locator("strong")).to_have_text("3741 mV")
        for frame in (b'{"online":true}\n', b'{"online":true,"soc":-1,"mv":true}\n',
                      b'{"online":false,"soc":99}\n'):
            set_frame(frame)
            await expect(metrics.locator("strong")).to_have_text(["Indisponible"] * 8)
            set_frame(fresh_frame)
            await expect(battery).to_have_text("0 %")
        for method in ("POST", "PUT", "PATCH", "DELETE"):
            assert await fetch_status(page, endpoint, method) == 405
        for path in ("poweroff", "reboot", "settings"):
            assert await fetch_status(page, PREFIX + "api/" + path) == 404
        assert await fetch_status(page, "/api/auth/logout", "POST") == 200
        await expect(page.locator("#stats")).to_have_text("Session PiKVM requise")
        print("TLS negotiated:", tls["protocol"])
    finally:
        await context.close()


async def check_expiry(browser, origin):
    context = await browser.new_context()
    try:
        page = await context.new_page()
        await page.goto(origin + "/login/")
        # The native UI has hour-long presets. Request a short lifetime using
        # the same login endpoint so the fixture can exercise actual expiry.
        result = await page.evaluate("""async () => (await fetch('/api/auth/login', {
            method: 'POST',
            body: new URLSearchParams({user:'admin', passwd:'Synthetic-Replaced-2026!', expire:'4'})
        })).status""")
        assert result == 200
        assert (await page.goto(origin + PREFIX)).status == 200
        await expect(page.get_by_text("3741 mV", exact=True)).to_be_visible()
        await expect(page.locator("#stats")).to_have_text("Session PiKVM requise", timeout=10000)
        assert await fetch_status(page, PREFIX + "api/status") == 401
    finally:
        await context.close()
