import importlib.util
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
import unittest


path = Path(__file__).resolve().parents[1] / "scripts/serve_soldered_readonly.py"
spec = importlib.util.spec_from_file_location("soldered_readonly", path)
dashboard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dashboard)


class SolderedCacheTest(unittest.TestCase):
    def test_only_fresh_valid_envelopes_reach_dashboard(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "status.json"
            self.assertEqual(dashboard.live_cache(path), {})
            path.write_text('{"online":true')
            self.assertEqual(dashboard.live_cache(path), {})
            data = {"online": True, "soc": 0, "monotonic": time.monotonic() - 3}
            path.write_text(json.dumps(data))
            self.assertEqual(dashboard.live_cache(path), {})
            data["monotonic"] = time.monotonic() + 2
            path.write_text(json.dumps(data))
            self.assertEqual(dashboard.live_cache(path), {})
            data["monotonic"] = time.monotonic()
            path.write_text(json.dumps(data))
            self.assertEqual(dashboard.live_cache(path)["soc"], 0)
