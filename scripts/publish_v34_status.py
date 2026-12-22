"""Publish telemetry from the existing V3.4 owner. No second UART reader."""
import hashlib
import json
import os
from pathlib import Path
import runpy
import sys
import time

SOURCE = Path("/root/PiKVM_V3_4.py")
EXPECTED = "8e37b5e80ccf5849a246574329c2e596cc02268f0a74441260c801bb95fe059b"
SHARED = Path("/run/pikvm-v34-status")


def main():
    if hashlib.sha256(SOURCE.read_bytes()).hexdigest() != EXPECTED:
        raise SystemExit("V3.4 source differs from the verified release")
    entry = runpy.run_path(str(SOURCE))["main"]
    namespace = entry.__globals__
    ask = namespace["ask"]
    display = None
    if "--oled-trial" in sys.argv:
        sys.argv.remove("--oled-trial")
        # The service starts Python in isolated mode. The installation is root-owned.
        sys.path[:0] = [str(Path(__file__).resolve().parent), "/usr/local/lib/portable-original"]
        from pikvm_oled_app32 import Display
        display = Display(namespace["frame"])
        original_os = namespace["os"]

        class ObservedSerial:
            def __getattr__(self, name):
                return getattr(original_os, name)

            def read(self, fd, size):
                chunk = original_os.read(fd, size)
                display.observe(chunk)
                return chunk

        namespace["os"] = ObservedSerial()
    previous = 0.0

    def relay(fd, op, reply, *args):
        nonlocal previous
        fields = ask(fd, op, reply, *args)
        if display is not None and op == "PING3X" and len(fields) == 9:
            try:
                display.relay(fd, args, fields)
            except (OSError, ValueError):
                display.pending = None
        now = time.monotonic()
        if op == "PING3X" and len(fields) == 9 and now - previous >= 1:
            previous = now
            try:
                mv, soc, position, clicks, _, gp11, *_ = map(int, fields)
                if gp11 == 0:
                    data = dict(online=True, mv=mv, soc=soc, position=position,
                                clicks=clicks, monotonic=now)
                    temporary = SHARED / ".status.tmp"
                    temporary.write_text(json.dumps(data))
                    os.chmod(temporary, 0o644)
                    temporary.replace(SHARED / "status.json")
            except (OSError, ValueError):
                pass  # Telemetry publication must not interfere with V3.4.
        return fields

    namespace["ask"] = relay
    entry()


if __name__ == "__main__":
    main()
