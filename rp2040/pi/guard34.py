"""Cold path for the V3.4 bridge. No GPIO writes. Called with the UART inherited."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys

DIGEST = "8e37b5e80ccf5849a246574329c2e596cc02268f0a74441260c801bb95fe059b"
LOCKS = ("pikvm-image-folders", "pikvm-usb-transfer", "pikvm-share-storage",
         "pikvm-portable-install", "pikvm-maintenance", "pikvm-update")
BLOCKERS = ("pikvm-stop.lock", "pikvm-share/lease.json", "pikvm-update",
            "pikvm-maintenance", "pacman.pid")


def require(ok):
    if not ok:
        raise RuntimeError("V3.4 safety check failed")


def absent(path):
    try:
        path.lstat()
    except FileNotFoundError:
        return True
    return False


def check_storage(root, count):
    run = root / "run"
    msd = root / "var/lib/kvmd/msd"
    require(all(absent(run / name) for name in BLOCKERS))
    require(absent(root / "var/lib/pacman/db.lck"))
    for path, key, allowed in ((run / "pikvm-usb-transfer-state.json", "state", ("ready", "done")),
                               (msd / ".pikvm-transfer-journal.json", "stage", ("done",))):
        if not absent(path):
            require(json.loads(path.read_text())[key] in allowed)
    mounts = {}
    for line in (root / "proc/mounts").read_text().splitlines():
        device, target, fs, opts, *_ = line.split()
        require(not target.startswith("/var/lib/kvmd/msd/"))
        if device.startswith("/dev/") or fs in ("ext4", "vfat", "exfat", "iso9660"):
            require("ro" in opts.split(",") and fs not in ("iso9660", "exfat"))
        mounts[target] = opts.split(",")
    for path in ("/", "/boot", "/var/lib/kvmd/msd"):
        require("ro" in mounts[path])
    gadgets = root / "sys/kernel/config/usb_gadget"
    require([p.name for p in gadgets.iterdir()] == ["kvmd"])
    functions = gadgets / "kvmd/functions"
    drives = {p.name for p in functions.iterdir() if p.name.startswith("mass_storage.")}
    require(count in (1, 2) and drives == {f"mass_storage.usb{i}" for i in range(count)})
    for name in drives:
        folder = functions / name
        require([p.name for p in folder.iterdir() if p.name.startswith("lun.")] == ["lun.0"])
        require(not (folder / "lun.0/file").read_bytes().strip())

    def fail(error):
        raise error

    for _, _, files in os.walk(msd, onerror=fail):
        require(not any(f.endswith(".incomplete") for f in files))


@contextlib.contextmanager
def reserve(root, count):
    run = root / "run"
    with contextlib.ExitStack() as stack:
        for name in LOCKS:
            fd = os.open(run / (name + ".lock"), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
            stack.callback(os.close, fd)
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        marker = run / "pikvm-poweroff-requested"
        marker.touch(mode=0o600, exist_ok=False)
        try:
            check_storage(root, count)
            yield
        except BaseException:
            marker.unlink()
            raise


def inactive(unit):
    result = subprocess.run(["systemctl", "show", unit, "-p", "ActiveState", "--value"],
                            capture_output=True, text=True, timeout=5)
    require(result.returncode == 0 and result.stdout.strip() == "inactive")


def preflight():
    require(os.geteuid() == 0)
    require(not any(x.startswith(("console=ttyAMA0", "console=serial0"))
                    for x in Path("/proc/cmdline").read_text().split()))
    for name in ("pikvm-bouton34", "pikvm-rp2040", "serial-getty@ttyAMA0",
                 "pikvm-power-hold", "pikvm-button-menu", "pikvm-auto-shutdown"):
        inactive(name + ".service")
    require(absent(Path("/usr/lib/systemd/system-shutdown/pikvm-power-cut")))
    require(subprocess.run(["fuser", "/dev/ttyAMA0"], timeout=5).returncode == 1)


def stop(mode):
    test = mode == "pty"
    root = Path.cwd() if test else Path("/")
    if test:
        require(os.ttyname(0).startswith("/dev/pts/"))
    else:
        require(os.geteuid() == 0 and os.ttyname(0) == "/dev/ttyAMA0")
    src = root / "root/PiKVM_V3_4.py"
    require(hashlib.sha256(src.read_bytes()).hexdigest() == DIGEST)
    host = runpy.run_path(str(src))
    env = host["shutdown"].__globals__
    if test:
        # Never run verify(), sync or systemctl on the test host.
        class FakeSystem:
            read = staticmethod(os.read)
            write = staticmethod(os.write)

            @staticmethod
            def sync():
                pass

            @staticmethod
            def run(args, check):
                require(args == ["systemctl", "poweroff"] and check)
                require(absent(root / "refuse"))
                (root / "simulated").touch()

        env.update(os=FakeSystem, subprocess=FakeSystem, verify=lambda: None)
    count = int((root / "etc/pikvm-v34/luns").read_text())

    def guard():
        check_storage(root, count)
        return "" if test else host["guard"]()

    env["guard"] = guard
    with reserve(root, count):
        require(not guard())
        if not test:
            inactive("reboot.target")
            inactive("shutdown.target")
            inactive("system-update.target")
        host["shutdown"](0)


if __name__ == "__main__":
    mode, = sys.argv[1:]
    if mode == "check":
        preflight()
    elif mode in ("stop", "pty"):
        stop(mode)
    else:
        sys.exit(2)
