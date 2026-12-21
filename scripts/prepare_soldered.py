"""Versioned staging only. No registration, GPIO, UART or system service changes."""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

SOURCE = Path(__file__).resolve().parents[1]
VERSION = "0.2.0-rc.13.2"
# Reviewed path + byte manifests. Update only after reviewing a new payload.
EXPECTED = {
    "web": "90c88f781b44f1c4984309bf6030904537fc6717dcec1482723672ba0cb8c7a9",
    "iso": "a54e8efa717cbe4596b9322d62e8f19c4093539f59d159e8285d7c42e4be33c7",
    "share": "79e99963cfadaec9e3d18c6f609270fdca0f0d8425bdce867c57e7c132f44438",
    "wifi": "9205322386bffa51feac8feb87d1ce513528fccd9d543b2a3c36e5e5635050c5",
    "accounts": "baa33328cecc7b8e9f817948f7ea7bdfcfd236086c8d155874c08fa5e482e4e1",
}
MODULES = {
    "web": ["web/extras/portable-os/*", "web/extras/portable-os/core/*",
            "web/extras/portable-os/modules/*", "scripts/pikvm-portable-api",
            "scripts/pikvm_config.py", "scripts/pikvm_activity.py", "scripts/pikvm_settings.py"],
    "iso": ["web/extras/image-manager/*", "scripts/pikvm-image-folders",
            "scripts/pikvm_iso.py", "scripts/pikvm_transfer.py", "scripts/pikvm-usb-transfer"],
    "share": ["web/extras/pikvm-share/*", "scripts/pikvm-share-api", "scripts/pikvm-share-remount"],
    "wifi": ["web/extras/wifi-wizard/*", "scripts/wifi-wizard-api", "scripts/pikvm-hotspot"],
    "accounts": ["scripts/pikvm_security*.py", "scripts/pikvm_access.py", "scripts/pikvm_ssh.py"],
}
EXTENSIONS = {"", ".py", ".js", ".svg", ".html", ".json", ".css"}
BASE = Path("/var/lib/pikvm-portable-stage")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest(module):
    version = json.loads((SOURCE / "web/extras/portable-os/package.json").read_text())["version"]
    require(version == VERSION, "Version UI inattendue")
    files = {}
    for pattern in MODULES[module]:
        paths = sorted(SOURCE.glob(pattern))
        require(paths, pattern)
        for p in paths:
            require(not p.is_symlink() and p.resolve().is_relative_to(SOURCE), str(p))
            if p.is_file():
                require(p.suffix in EXTENSIONS, str(p))
                files[p.relative_to(SOURCE).as_posix()] = sha(p)
    data = {"version": version, "module": module, "files": files}
    require(identity(data) == EXPECTED[module], "Manifeste source divergent " + module)
    return data


def verify(folder, data):
    require(not folder.is_symlink(), "Lien de lot interdit")
    actual = {}
    for p in folder.rglob("*"):
        require(not p.is_symlink(), "Lien interdit")
        if p.is_file():
            actual[p.relative_to(folder).as_posix()] = sha(p)
    require(actual == data["files"], "Contenu du lot divergent")


def current(base):
    index = base / "index.json"
    require(not index.is_symlink(), "Index détourné")
    return json.loads(index.read_text()) if index.exists() else {}


def validate(base, state):
    for module, data in state.items():
        require(module in MODULES and data["module"] == module, "Lot inconnu")
        verify(base / identity(data), data)


def identity(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def atomic(path, obj):
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as out:
        json.dump(obj, out, sort_keys=True)
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, path)


def transaction(base, modules, rollback=None, post=lambda: None):
    require(not base.is_symlink(), "Racine détournée")
    base.mkdir(mode=0o700, parents=True, exist_ok=True)
    before = current(base)
    validate(base, before)
    after = before.copy()
    if rollback:
        require(rollback.isdigit(), "Identifiant de restauration incorrect")
        after = json.loads((base / f"backup-{rollback}.json").read_text())
    else:
        for module in modules:
            data = manifest(module)
            target = base / identity(data)
            if not target.exists():
                with tempfile.TemporaryDirectory(dir=base) as tmp:
                    tree = Path(tmp) / "tree"
                    for name in data["files"]:
                        dst = tree / name
                        dst.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(SOURCE / name, dst)
                    verify(tree, data)
                    tree.rename(target)
            verify(target, data)
            after[module] = data
    validate(base, after)
    ident = str(time.time_ns())
    backup = base / f"backup-{ident}.json"
    atomic(backup, before)
    require(json.loads(backup.read_text()) == before, "Sauvegarde illisible")
    with (base / "operations.log").open("a") as log:
        print(ident, "begin", sorted(after), file=log, flush=True)
        try:
            atomic(base / "index.json", after)
            require(current(base) == after, "Index incohérent")
            validate(base, current(base))
            post()
            print(ident, "verified", file=log, flush=True)
        except BaseException:
            atomic(base / "index.json", before)
            print(ident, "restored", file=log, flush=True)
            raise
    return ident


def output(*args):
    return subprocess.check_output(args, text=True, timeout=15).strip()


def readonly():
    for path in ("/", "/boot", "/var/lib/kvmd/msd"):
        require("ro" in output("findmnt", "-n", "-o", "OPTIONS", path).split(","), path)


def services():
    for unit in ("sshd", "kvmd", "kvmd-nginx"):
        require(output("systemctl", "is-active", unit) == "active", unit)
    for unit in ("pikvm-rp2040", "pikvm-power-hold", "pikvm-button-menu",
                 "pikvm-auto-shutdown", "pikvm-oled-custom"):
        require(output("systemctl", "show", unit+".service", "-p", "ActiveState",
                       "--value") == "inactive", unit)
    if Path("/etc/systemd/system/pikvm-bouton34.service").exists():
        require(output("systemctl", "is-active", "pikvm-bouton34") == "active", "V3.4")


@contextlib.contextmanager
def writable(runtime=Path("/run")):
    import fcntl
    require(os.geteuid() == 0, "root requis")
    os.umask(0o077)
    with (runtime / "pikvm-portable-install.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        readonly()
        services()
        require(output("pacman", "-Q", "kvmd").split()[1].split("-")[0] == "4.213", "KVMD")
        require(not BASE.is_symlink() and BASE.resolve() == BASE, "Destination invalide")
        if BASE.exists():
            require(BASE.stat().st_uid == 0 and not BASE.stat().st_mode & 0o077, "Droits")
        marker = runtime / "pikvm-stop.lock"
        marker.touch(mode=0o600, exist_ok=False)
        try:
            require(not (runtime / "pikvm-poweroff-requested").exists(), "Arrêt en cours")
            subprocess.run(["/usr/bin/rw"], check=True)
            yield
        finally:
            os.sync()
            subprocess.run(["/usr/bin/ro"], check=True)
            readonly()
            marker.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module", choices=MODULES, action="append", default=[])
    parser.add_argument("--rollback")
    parser.add_argument("--stage", action="store_true", help="Persist inactive payloads on PiKVM")
    args = parser.parse_args()
    require(bool(args.module) != bool(args.rollback), "Sélectionner des lots ou une sauvegarde")
    for name in args.module:
        print(json.dumps(manifest(name), indent=2))
    if args.rollback:
        require(args.rollback.isdigit(), "Identifiant invalide")
        print("Restaurer index", args.rollback)
    print("Destination inactive", BASE)
    if args.stage:
        with writable():
            print("Sauvegarde", transaction(BASE, args.module, args.rollback, services))


if __name__ == "__main__":
    main()
