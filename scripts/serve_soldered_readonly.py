"""Consultation RC13.2 served behind the native PiKVM nginx."""
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from readonly_preview import Handler, PAGE, status


def live_cache(path=Path("/run/pikvm-v34-status/status.json")):
    try:
        with path.open() as stream:
            item = json.loads(stream.read(512))
        if item.get("online") is True and 0 <= time.monotonic() - item["monotonic"] <= 2.5:
            return item
    except (OSError, KeyError, TypeError, ValueError, AttributeError):
        pass
    return {}


class Dashboard(Handler):
    page = PAGE.replace("environnement isolé".encode(), "PiKVM · lecture seule".encode()).replace(
        b'<section class="stats"', b'<p><a href="/">Interface native PiKVM</a></p><section class="stats"')

    def metrics(self):
        result = status(None, live_cache())
        for field in result["metrics"].values():
            if field["source"] == "Pont APP32":
                field["source"] = "RP2040 · V3.4"
        try:
            load = float(Path("/proc/loadavg").read_text().split()[0])
            result["metrics"]["CPU"] = {
                "value": load, "unit": "", "source": "Charge moyenne sur une minute",
            }
        except (OSError, ValueError, IndexError):
            pass
        try:
            fields = {}
            for line in Path("/proc/meminfo").read_text().splitlines():
                label, _, amount = line.partition(":")
                if label in ("MemTotal", "MemAvailable"):
                    fields[label] = int(amount.split()[0])
            used = fields["MemTotal"] - fields["MemAvailable"]
            if used >= 0:
                result["metrics"]["Mémoire"] = {
                    "value": round(used / 1024, 1), "unit": " Mio", "source": "RAM utilisée",
                }
        except (OSError, ValueError, IndexError, KeyError):
            pass
        try:
            temperature = int(Path("/sys/class/thermal/thermal_zone0/temp").read_text())
            if -40000 <= temperature <= 150000:
                result["metrics"]["Température"] = {
                    "value": temperature / 1000, "unit": " °C", "source": "Zone thermique Linux",
                }
        except (OSError, ValueError):
            pass
        return result


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8769), Dashboard).serve_forever()
