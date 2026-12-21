"""Linux-only integration test. The slave is always a newly allocated PTY."""
import importlib.util
import os
from pathlib import Path
import pty
import select
import shutil
import socket
import subprocess
import tempfile
import time

BASE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("guard", BASE / "pi/guard34.py")
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)


def frame(raw):
    return raw + b"*%02X\n" % (sum(raw) & 255)


def fixtures(root):
    for name in ("run", "proc", "etc/pikvm-v34", "root", "var/lib/kvmd/msd",
                 "sys/kernel/config/usb_gadget/kvmd/functions/mass_storage.usb0/lun.0"):
        (root / name).mkdir(parents=True)
    (root / "etc/pikvm-v34/luns").write_text("1")
    shutil.copy(BASE / "pi/guard34.py", root)
    shutil.copy(BASE / "bench/micropython-v34/PiKVM_V3_4.py", root / "root")
    mounts = root / "proc/mounts"
    good = "".join(f"/dev/test {p} ext4 ro 0 0\n" for p in ("/", "/boot", "/var/lib/kvmd/msd"))
    mounts.write_text(good)
    lun = next(root.rglob("lun.0")) / "file"
    lun.touch()
    guard.check_storage(root, 1)
    for path, data in [(lun, "iso"), (mounts, good.replace(" ro ", " rw ")),
                       (root / "run/pikvm-stop.lock", ""), (root / "run/pikvm-update", ""),
                       (root / "run/pikvm-usb-transfer-state.json", '{"state":"importing"}'),
                       (root / "var/lib/kvmd/msd/.upload.incomplete", "")]:
        prev = path.read_bytes() if path.exists() else None
        path.write_text(data)
        try:
            guard.check_storage(root, 1)
        except RuntimeError:
            pass
        else:
            raise AssertionError(path)
        if prev is None:
            path.unlink()
        else:
            path.write_bytes(prev)
    try:
        guard.check_storage(root, 2)
    except RuntimeError:
        pass
    else:
        raise AssertionError("missing LUN")
    with guard.reserve(root, 1):
        try:
            with guard.reserve(root, 1):
                raise AssertionError("second reservation")
        except BlockingIOError:
            pass
    (root / "run/pikvm-poweroff-requested").unlink()


def monitor(root, master, proc):
    stream = os.fdopen(os.dup(master), "rb", buffering=0)

    def recv():
        assert select.select([stream], [], [], 7)[0], proc.poll()
        line = stream.readline()
        assert line and frame(line[:-4]) == line, line
        return line[:-4].split(b",")

    def respond(tag, seq, args=b""):
        os.write(master, frame(tag + b"," + seq + args))

    def hello():
        op, seq = recv()
        assert op == b"INFO32"
        respond(b"STATE32", seq, b",0,0,1,0,1,2")
        op, seq, *args = recv()
        assert op == b"PING34" and len(args) == 6
        respond(b"PONG34", seq)

    def tick(down, bad=False):
        op, seq, *args = recv()
        assert op == b"PING3X" and len(args) == 6 and int(args[4]) > 0
        data = b"PONG3X," + seq + b",3760,57,-4,9,%d,0,5,100,100" % down
        if bad:
            os.write(master, b"junk\n" + b"x"*300 + b"\n" + data + b"*GG\n")
            respond(b"PONG3X", b"deadbeef", b",3760,57,3,1,1,0,1,1,1")
            os.write(master, frame(data)[:9])
            time.sleep(.02)
            os.write(master, frame(data)[9:])
        else:
            os.write(master, frame(data))
        return args[-1].split(b"/")[-1]

    def status():
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(2)
            s.connect(str(root / "status.sock"))
            return s.recv(512)

    hello()
    tick(1, True)
    # The PTY write completes before the bridge consumes and publishes it.
    deadline = time.monotonic() + 1
    snapshot = status()
    while snapshot == b'{"online":false}\n' and time.monotonic() < deadline:
        time.sleep(.01)
        snapshot = status()
    assert b'"position":-4' in snapshot, snapshot
    missed = recv()
    assert missed[0] == b"PING3X"
    retry = recv()
    assert retry[0] == b"PING3X" and retry[1] != missed[1] and retry[-1] == b"-/WAIT"
    respond(b"PONG3X", retry[1], b",3760,57,-4,9,1,0,5,100,100")
    for _ in range(34):
        assert tick(1) == b"WAIT"
    for _ in range(13):
        tick(0)
    for _ in range(4):
        tick(1)
    for _ in range(12):
        tick(0)
    for _ in range(34):
        tick(1)
    lost = recv()
    assert lost[0] == b"PING3X"
    os.write(master, b"PONG3X,partial")
    time.sleep(.6)
    assert b'"online":false' in status()
    retry = recv()
    assert retry[0] == b"PING3X" and retry[1] != lost[1] and retry[-1] == b"-/WAIT"
    # A late reply from the first request must not revive the snapshot.
    respond(b"PONG3X", lost[1], b",3760,57,-4,9,0,0,5,100,100")
    assert b'"online":false' in status()
    hello()
    for _ in range(14):
        tick(0)
    stat = Path(f"/proc/{proc.pid}/stat")
    ticks = lambda: sum(map(int, stat.read_text().split()[13:15]))
    start, cpu = time.monotonic(), ticks()
    loops = int(os.environ.get("V34_CYCLES", "120"))
    for _ in range(loops):
        assert tick(0) == b"READY"
    elapsed = time.monotonic() - start
    percent = 100 * (ticks()-cpu) / os.sysconf("SC_CLK_TCK") / elapsed
    memory = Path(f"/proc/{proc.pid}/smaps_rollup").read_text().splitlines()
    print("V34_BENCH", loops, round(elapsed, 2), "seconds", round(percent, 3), "cpu%",
          *(" ".join(l.split()) for l in memory if l.startswith(("Rss:", "Pss:", "Private_Dirty:"))))

    for fail in (True, False):
        if fail:
            (root / "refuse").touch()
        for _ in range(35):
            hint = tick(1)
        assert hint == b"GO"
        for _ in range(15):
            parts = recv()
            if parts[0] == b"INFO32":
                respond(b"STATE32", parts[1], b",0,0,1,0,1,2")
                break
            assert parts[0] == b"PING3X"
            respond(b"PONG3X", parts[1], b",-1,-1,0,0,0,0,0,0,0")
        else:
            raise AssertionError("no INFO32 after release")
        op, seq = recv()
        assert op == b"ARM32"
        respond(b"ARMED32", seq)
        if fail:
            op, seq = recv()
            assert op == b"CANCEL32"
            respond(b"OK32", seq)
            (root / "refuse").unlink()
            assert tick(0) == b"LOCK"
            for _ in range(55):
                tick(0)
    assert proc.wait(timeout=5) == 0 and (root / "simulated").exists()


with tempfile.TemporaryDirectory() as work:
    root = Path(work)
    fixtures(root)
    master, slave = pty.openpty()
    binary = Path(os.environ.get("V34_BINARY", BASE / "pi/pikvm-v34")).resolve()
    process = subprocess.Popen([binary, "--pty", os.ttyname(slave)], cwd=root)
    try:
        monitor(root, master, process)
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
        os.close(master)
        os.close(slave)
