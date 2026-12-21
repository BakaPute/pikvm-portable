"""Offline checks for the immutable recovery bundle. No device imports or I/O."""
import ast
import hashlib
from pathlib import Path
import unittest


BENCH = Path(__file__).resolve().parents[1] / "rp2040/bench/micropython-v34"
HOST = (BENCH / "PiKVM_V3_4.py").read_bytes()
TREE = ast.parse(HOST)


class Bench(unittest.TestCase):
    def test_delivery(self):
        names = set()
        for line in (BENCH / "SHA256SUMS").read_text().splitlines():
            digest, name = line.split("  ")
            names.add(name)
            data = (BENCH / name).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest, name)
            if name.endswith(".py"):
                compile(data, name, "exec")
        self.assertEqual(names, {"PiKVM_V3_4.py", "RP2040_V3_2.py", "README.md", "Publier.ps1"})

    def test_payloads(self):
        # Only the two reviewed assignments, including the final LF of v32.
        assignments = [node for node in TREE.body
                       if isinstance(node, (ast.Assign, ast.AugAssign))
                       and ast.unparse(node).startswith("apps")]
        self.assertEqual(len(assignments), 2)
        scope = {"__builtins__": {}}
        exec(compile(ast.Module(assignments, []), "apps", "exec"), scope)
        for version, digest in {
            "v32": "14014c73c6e00a991c4699ab8ce68de7d5557e884cac2631bbe3f545c92020e3",
            "v34": "e6f1b4926caafeb5fc293f33fc99bbb3d6cbf8dac1dcfce014a94e9a43297f03",
        }.items():
            data = scope["apps"][version]
            self.assertEqual(hashlib.sha256(data).hexdigest(), digest)
            compile(data, version, "exec")

    def test_gestures(self):
        gesture = next(node for node in TREE.body
                       if isinstance(node, ast.ClassDef) and node.name == "Gesture")
        scope = {}
        exec(compile(ast.Module([gesture], []), "Gesture", "exec"), scope)
        for name, samples, expected in (
            ("boot held", [1]*50 + [0]*20, 0),
            ("short", [0]*15 + [1]*20 + [0]*20, 0),
            ("await release", [0]*15 + [1]*45, 0),
            ("long", [0]*15 + [1]*35 + [0]*15, 1),
            ("stuck", [0]*15 + [1]*110 + [0]*20, 0),
            ("link gap", [0]*15 + [1]*33 + [None]*10 + [0]*20, 0),
        ):
            with self.subTest(name=name):
                button = scope["Gesture"]()
                events = [button.step(i / 10, state) for i, state in enumerate(samples)
                          if state is not None]
                self.assertEqual(events.count("STOP"), expected)
