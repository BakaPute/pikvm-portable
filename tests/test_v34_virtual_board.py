"""Run the archived MCU application against virtual pins, time, flash and UART."""
import ast
import hashlib
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

HOST = Path(__file__).resolve().parents[1] / "rp2040/bench/micropython-v34/PiKVM_V3_4.py"
APP = next(n.value for n in ast.walk(ast.parse(HOST.read_bytes()))
           if isinstance(n, ast.Constant) and isinstance(n.value, str)
           and n.value.startswith("# PIKVM-APP32") and "V3.4" in n.value)
digest = lambda data: hashlib.sha256(data).hexdigest()


class End(BaseException):
    pass


class Pin:
    IN, OUT, PULL_UP, PULL_DOWN, IRQ_RISING, IRQ_FALLING = range(6)

    def __init__(self, number, *args):
        self.number = number
        self.level = 0
        self.handler = None

    def value(self):
        return self.level

    def irq(self, handler, **kwargs):
        self.handler = handler

    def set(self, value):
        if self.level != value:
            self.level = value
            if self.handler:
                self.handler(self)


class Board:
    def __init__(self, flash):
        self.pins = [Pin(i) for i in range(17)]
        self.incoming = b""
        self.responses = []
        self.cut = []
        self.flash = flash
        self.time = -1500

    def send(self, op, args=""):
        raw = (op + ",1234abcd" + args).encode()
        self.incoming += raw + b"*%02X\n" % (sum(raw) & 255)

    def read(self, n):
        block, self.incoming = self.incoming[:n], self.incoming[n:]
        return block

    def any(self):
        return len(self.incoming)

    def write(self, data=None):
        if data:
            self.responses.append(data)

    def __setitem__(self, key, value):
        pass

    def readfrom_mem(self, addr, reg, size):
        if self.time >= 2000:
            raise OSError
        return {2: 48000, 4: 12800}[reg].to_bytes(size, "big")

    def writeto(self, addr, packet):
        raise OSError("no display")

    def run(self, events, app=APP, external=2, boot_ok=lambda: None):
        def sleep(ms):
            self.time += ms
            while events and events[0][0] <= self.time:
                _, target, value = events.pop(0)
                if target == "end":
                    raise End
                if isinstance(target, str):
                    self.send(target, value)
                else:
                    self.pins[target].set(value)

        class Pins(Pin):
            def __new__(cls, number, *args):
                return self.pins[number]

        machine = SimpleNamespace(Pin=Pins, SoftI2C=lambda **kw: self, UART=lambda *a, **kw: self,
                                  disable_irq=lambda: 0, enable_irq=lambda _: None)
        modules = dict(machine=machine, neopixel=SimpleNamespace(NeoPixel=lambda *a: self),
                       framebuf=SimpleNamespace(FrameBuffer=lambda *a: SimpleNamespace(
                           fill=lambda *a: None, fill_rect=lambda *a: None,
                           text=lambda *a: None), MONO_VLSB=0),
                       time=SimpleNamespace(ticks_ms=lambda: self.time, ticks_diff=lambda a,b: a-b,
                                            sleep_ms=sleep))
        hold = SimpleNamespace(value=lambda *a: self.cut.append(self.time) if a else 1)
        fake_os = SimpleNamespace(sync=lambda: None,
                                  rename=lambda a,b: (self.flash/a).rename(self.flash/b))
        scope = {"open": lambda name, mode: (self.flash/name).open(mode), "print": lambda *a: None}
        assert digest(APP.encode()) == "e6f1b4926caafeb5fc293f33fc99bbb3d6cbf8dac1dcfce014a94e9a43297f03"
        exec(app, scope)
        with patch.dict("sys.modules", modules), patch.dict("sys.modules", os=fake_os):
            try:
                scope["run"](hold, boot_ok, external, digest)
            except End:
                return
        raise AssertionError("unexpected exit")


class VirtualBoard(unittest.TestCase):
    def test_local_oled_updates_without_uart_and_keeps_shutdown_guard(self):
        sys.path.insert(0, str(HOST.parents[3] / "scripts"))
        try:
            from build_local_oled_app32 import build
            trial = build()
        finally:
            sys.path.pop(0)
        with tempfile.TemporaryDirectory() as directory:
            board = Board(Path(directory))
            writes = []
            def write(_, packet):
                if packet[0] == 0x40:
                    writes.append((board.time, len(packet)))
                return len(packet)
            board.writeto = write
            promoted = []
            board.run([(305, 4, 1), (310, 3, 1), (315, 4, 0), (320, 3, 0),
                       (700, "ARM32", ""), (1100, 11, 1), (1200, 11, 0),
                       (1300, 11, 1), (1550, "end", None)],
                      app=trial, external=1, boot_ok=lambda: promoted.append(True))
            reaction = [tick for tick, size in writes if 320 <= tick < 350 and size <= 49]
            self.assertTrue(reaction)
            self.assertFalse(promoted)
            self.assertEqual(len(board.cut), 1)
            self.assertGreaterEqual(board.cut[0], 1460)

    def test_archived_loader_consumes_unconfirmed_trial(self):
        source = HOST.with_name("RP2040_V3_2.py").read_bytes()
        tree = ast.parse(source)
        boot_ok = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "boot_ok")
        loader = compile(ast.Module([boot_ok, tree.body[-1]], []), "loader", "exec")
        with tempfile.TemporaryDirectory() as directory:
            flash = Path(directory)
            stable = flash / "active32.py"
            stable.write_bytes(b"stable")
            (flash / "next32.py").write_bytes(b"candidate")
            calls = []
            os = SimpleNamespace(listdir=lambda: [entry.name for entry in flash.iterdir()],
                                 rename=lambda old, new: (flash / old).replace(flash / new),
                                 sync=lambda: None)
            trial = SimpleNamespace(run=lambda *args: calls.append(args[2]))
            active = SimpleNamespace(run=lambda *args: calls.append(args[2]))
            with patch.dict("sys.modules", trial32=trial, active32=active):
                for _ in range(2):
                    exec(loader, dict(os=os, hold=None, external=0, sha=digest))
            self.assertEqual(calls, [1, 2])
            self.assertEqual((flash / "trial32.py").read_bytes(), b"candidate")
            self.assertEqual(stable.read_bytes(), b"stable")

    def test_oled_trial_requires_complete_raster_and_never_promotes(self):
        sys.path.insert(0, str(HOST.parents[3] / "scripts"))
        try:
            from build_oled_app32 import build
            trial = build()
        finally:
            sys.path.pop(0)
        raster = bytes(range(128)) * 8
        ping = ",0,10,380,210,389,-/READY"
        def commands(at, bitmap):
            return [(at + offset, "OLED32", f",{offset},{bitmap[offset:offset+32].hex()}")
                    for offset in range(0, len(bitmap), 32)]
        for complete in (False, True):
            with self.subTest(complete=complete), tempfile.TemporaryDirectory() as directory:
                board = Board(Path(directory))
                written = []
                def write(_, packet):
                    written.append(bytes(packet))
                    return len(packet)
                board.writeto = write
                promoted = []
                board.run([(100, "PING3X", ping), (105, "OLEDCAP32", "")]
                          + commands(200, raster if complete else raster[:-32])
                          + [(1300, "OLEDEND32", "," + digest(raster)), (1450, "end", None)],
                          app=trial, external=1, boot_ok=lambda: promoted.append(True))
                self.assertEqual(any(b"OLEDOK32," in value for value in board.responses), complete)
                self.assertTrue(any(b"OLEDYES32," in value for value in board.responses))
                self.assertEqual(written.count(b"\x40" + raster[:128]), 8 if complete else 0)
                self.assertFalse(promoted)
                self.assertFalse(board.cut)

    def board(self, events, end):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        board = Board(Path(tmp.name))
        board.run(events + [(end, "end", None)])
        return board

    def test_power(self):
        for command, t, high, low, cut in [
            ("ARM32", 700, 100, 100, True), ("INFO32", 700, 100, 100, False),
            ("ARM32", 700, 65, 100, False), ("ARM32", 700, 100, 155, False),
            ("ARM32", 121000, 100, 100, False), ("ARM32", 700, 500, 100, False)]:
            with self.subTest(case=(command, t, high, low)):
                result = self.board([(350, command, ""), (t, 11, 1),
                                     (t+high, 11, 0), (t+high+low, 11, 1)], t+high+low+400)
                self.assertEqual(bool(result.cut), cut)
                if cut:
                    self.assertGreaterEqual(result.cut[0], t+high+low+160)

    def test_encoder_bounce_and_i2c_loss(self):
        ping = ",0,0,0,0,0,-/READY"
        b = self.board([(100, 4, 1), (105, 4, 0), (110, 4, 1), (115, 3, 1),
                        (120, 4, 0), (125, 3, 0), (130, 5, 1), (135, 5, 0),
                        (200, "PING3X", ping), (2100, "PING3X", ping)], 2200)
        self.assertIn(b",3750,50,1,0,0,", b.responses[0])
        self.assertIn(b",-1,-1,1,0,0,", b.responses[1])
        self.assertFalse(b.cut)

    def test_reboot_and_cancel(self):
        # A normal reboot never sends ARM32. A cancelled arm must no longer cut
        # even if a later waveform would otherwise qualify.
        b = self.board([(350, "INFO32", ""), (5000, "PING34", ",0,0,0,0,0,-")], 5500)
        self.assertFalse(b.cut)
        b = self.board([(350, "ARM32", ""), (500, "CANCEL32", ""),
                        (850, 11, 1), (950, 11, 0), (1050, 11, 1)], 1500)
        self.assertFalse(b.cut)

    def test_interruption_preserves_application(self):
        payload = b"# PIKVM-APP32\npass\n"
        start = [(100, 5, 1), (1800, "BEGIN32", f",{len(payload)},{digest(payload)}"),
                 (1900, "DATA32", ",0," + payload.hex())]
        for end in (1950, 12000):
            b = self.board(start + [(end, "END32", "")], end+50)
            self.assertEqual((b.flash/"next32.py").exists(), end == 1950)
            self.assertFalse(b.cut)

    def test_bad_transfer_keeps_current_payload(self):
        payload = b"# PIKVM-APP32\npass\n"
        with tempfile.TemporaryDirectory() as directory:
            flash = Path(directory)
            stable = flash / "active32.py"
            stable.write_bytes(payload)
            board = Board(flash)
            board.run([(100, 5, 1), (1800, "BEGIN32", f",{len(payload)},{digest(payload)}"),
                       (1830, 5, 0), (1900, "DATA32", ",0," + b"x".hex()),
                       (1950, "END32", ""), (2000, "end", None)])
            self.assertEqual(stable.read_bytes(), payload)
            self.assertFalse((flash / "next32.py").exists())
            self.assertFalse(board.cut)

    def test_virtual_hour(self):
        events = [(t, "PING3X", ",0,10,380,210,389,-/READY") for t in range(100, 3600100, 100)]
        board = self.board(events, 3600100)
        self.assertEqual(len(board.responses), 36000)
        self.assertFalse(board.cut)

    def test_full_update_and_rollback_payloads(self):
        scope = {}
        assignments = [n for n in ast.parse(HOST.read_bytes()).body
                       if isinstance(n, (ast.Assign, ast.AugAssign)) and ast.unparse(n).startswith("apps")]
        exec(compile(ast.Module(assignments, []), "apps", "exec"), scope)
        for tag in ("v34", "v32"):
            data = scope["apps"][tag]
            events = [(100, 5, 1), (1800, "BEGIN32", f",{len(data)},{digest(data)}"), (1820, 5, 0)]
            events.extend((1900+i, "DATA32", f",{i},{data[i:i+32].hex()}") for i in range(0, len(data), 32))
            board = self.board(events + [(14000, "END32", "")], 14100)
            self.assertEqual((board.flash / "next32.py").read_bytes(), data)
            self.assertIn(b"SAVED32,1234abcd," + digest(data).encode(), board.responses[-1])
            self.assertFalse(board.cut)
