import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import pikvm_rp2040 as rp
from pikvm_access import required


class RevisionCTests(unittest.TestCase):
    def test_gateway_permissions(self):
        route = "/extras/portable-os/api/settings/rp2040"
        self.assertEqual(required("GET", route, None), ("system.diagnostics",))
        self.assertEqual(set(required("POST", route, {})),
                         {"system.settings", "oled.pages", "oled.notifications"})

    def test_historical_and_stale_status(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.object(rp, "PROFILE", root / "revision-c"), patch.object(rp, "RUNTIME", root):
                self.assertEqual(rp.status(), {"profile": "historical", "connected": False})
                rp.PROFILE.touch()
                (root / "status.json").write_text(json.dumps({"connected": True, "monotonic_ms": 0}))
                self.assertEqual(rp.status(), {"profile": "revision-c", "connected": False})

    def test_compare_and_set_with_one_pending_write(self):
        initial = [0, 65, 160, 0, 45, 70, 40, 3, 15, 5]
        changed = initial.copy()
        changed[2] = 200
        request = {"session": 12, "previous": initial, "values": changed}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            with patch.object(rp, "PROFILE", root / "revision-c"), patch.object(rp, "RUNTIME", root):
                rp.PROFILE.touch()
                (root / "status.json").write_text(json.dumps(
                    {"connected": True, "hardware_fresh": True, "settings": initial, "session": 12,
                     "monotonic_ms": int(time.monotonic() * 1000) & 0xffffffff}))
                with self.assertRaises(rp.HardwareError) as error:
                    rp.request({**request, "session": 11})
                self.assertEqual(error.exception.status, 409)
                result = rp.request(request)
                command = (root / "command").read_text().split()
                self.assertEqual(command[0], result["command"])
                self.assertEqual(list(map(int, command[1:])), [12] + initial + changed)
                with self.assertRaises(rp.HardwareError) as error:
                    rp.request(request)
                self.assertEqual(error.exception.status, 409)
        self.assertFalse(rp.valid_settings([False] + initial[1:]))
        self.assertFalse(rp.valid_settings(initial[:-1] + [initial[-2]]))

    def test_battery_reports_only_measured_values(self):
        state = {"hardware_fresh": True, "flags": 1, "millivolts": 3972, "centipercent": 5610}
        with patch.object(rp, "status", return_value=state):
            self.assertEqual(rp.battery_status(),
                             {"voltage": 3.972, "percent": 56.1, "charge_rate": None,
                              "charging": None, "state": "Alimentation inconnue"})
        with patch.object(rp, "status", return_value={**state, "hardware_fresh": False}):
            self.assertIsNone(rp.battery_status())
