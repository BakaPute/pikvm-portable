"""Wait for a CI-only HTTP fixture, surfacing its log on startup failure."""
import argparse
from http.client import HTTPConnection
import os
from pathlib import Path
import time
from urllib.parse import urlsplit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("url")
    parser.add_argument("pid", type=int)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    target = urlsplit(args.url)
    if target.scheme != "http" or target.hostname not in ("localhost", "127.0.0.1"):
        parser.error("Use a loopback HTTP fixture")
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if os.name == 'posix':
            try:
                os.kill(args.pid, 0)
            except ProcessLookupError:
                break
        connection = HTTPConnection(target.hostname, target.port, timeout=1)
        try:
            connection.request('GET', target.path or '/')
            if connection.getresponse().status == 200:
                return
        except OSError:
            pass
        finally:
            connection.close()
        time.sleep(0.2)
    if args.log.is_file():
        print(args.log.read_text(encoding="utf-8", errors="replace"), end="")
    raise SystemExit(f"Fixture unavailable: {args.url}")


if __name__ == "__main__":
    main()
