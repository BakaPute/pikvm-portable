import importlib.util
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("stage", Path(__file__).resolve().parents[1]
                                              / "scripts/prepare_soldered.py")
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)


class Stage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name) / "stage"

    def test_simulation(self):
        for module in stage.MODULES:
            files = stage.manifest(module)["files"]
            self.assertTrue(files)
            for name in files:
                self.assertFalse(name.startswith(("systemd", "rp2040", "config/")))
        self.assertFalse(self.base.exists())

    def test_reinstall_restore(self):
        first = stage.transaction(self.base, ["web"])
        before = stage.current(self.base)
        stage.transaction(self.base, ["web"])
        self.assertEqual(before, stage.current(self.base))
        second = stage.transaction(self.base, ["share", "iso", "wifi", "accounts"])
        self.assertEqual(set(stage.current(self.base)), set(stage.MODULES))
        stage.transaction(self.base, [], second)
        self.assertEqual(before, stage.current(self.base))
        stage.transaction(self.base, [], first)
        self.assertEqual({}, stage.current(self.base))

    def test_unreviewed_content(self):
        with patch.object(stage, "sha", return_value="unexpected"):
            with self.assertRaises(RuntimeError):
                stage.manifest("iso")

    def test_write_window_closes_after_failure(self):
        run = self.base.parent
        marker = run / "pikvm-stop.lock"
        events = []
        commands = types.SimpleNamespace(run=lambda args, check: events.append(args[0]))
        system = types.SimpleNamespace(geteuid=lambda: 0, umask=lambda mask: None,
                                       sync=lambda: events.append("sync"))
        with patch.multiple(stage, BASE=self.base.resolve(), os=system, subprocess=commands,
                            output=lambda *args: "kvmd 4.213-1", services=lambda: None,
                            readonly=lambda: events.append("checked")), patch.dict(
                                "sys.modules", fcntl=types.SimpleNamespace(
                                    flock=lambda *a: None, LOCK_EX=1, LOCK_NB=2)):
            with self.assertRaises(RuntimeError):
                with stage.writable(run):
                    self.assertTrue(marker.exists())
                    raise RuntimeError("interruption")
            self.assertEqual(events, ["checked", "/usr/bin/rw", "sync", "/usr/bin/ro", "checked"])
            self.assertFalse(marker.exists())
            marker.touch()
            with self.assertRaises(FileExistsError):
                with stage.writable(run):
                    self.fail("verrou ignoré")
            self.assertTrue(marker.exists())

    def test_automatic_recovery_and_drift(self):
        stage.transaction(self.base, ["iso"])
        before = stage.current(self.base)
        with self.assertRaises(RuntimeError):
            stage.transaction(self.base, ["web"], post=lambda: stage.require(False, "health"))
        self.assertEqual(before, stage.current(self.base))
        folder = self.base / stage.identity(before["iso"])
        (folder / "scripts/pikvm_iso.py").write_text("corrupt")
        with self.assertRaises(RuntimeError):
            stage.transaction(self.base, ["iso"])
