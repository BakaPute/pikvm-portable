from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from app32_update_lab import BootLab, UpdateError


class BootPolicy(unittest.TestCase):
    old = b"# PIKVM-APP32\nstatus = 'old'\n"
    new = b"# PIKVM-APP32\nstatus = 'new'\n"

    def setUp(self):
        root = self.enterContext(TemporaryDirectory())
        self.root = Path(root)
        self.lab = BootLab(self.root)
        self.stage(self.old)
        self.lab.boot()
        self.lab.confirm(sha256(self.old).hexdigest(), healthy=True)

    def stage(self, data, digest=None):
        self.lab.begin(len(data), digest or sha256(data).hexdigest())
        for i in range(0, len(data), 32):
            self.lab.block(i, data[i:i+32])
        self.lab.finish()

    def test_interrupted_transfer_and_bad_digest(self):
        self.lab.begin(len(self.new), sha256(self.new).hexdigest())
        self.lab.block(0, self.new[:6])
        with self.assertRaises(UpdateError):
            self.lab.finish()
        with self.assertRaises(UpdateError):
            self.stage(self.new, sha256(self.old).hexdigest())
        self.assertEqual(BootLab(self.root).boot()[2], self.old)

    def test_interruption_during_publication(self):
        with patch("app32_update_lab.os.replace", side_effect=OSError("interrupted rename")):
            with self.assertRaises(OSError):
                self.stage(self.new)
        self.assertTrue((self.root / "staging").exists())
        self.assertEqual(BootLab(self.root).boot()[2], self.old)

    def test_trial_failure_and_corruption(self):
        self.stage(self.new)
        self.assertEqual(self.lab.boot()[0], "trial")
        with self.assertRaises(UpdateError):
            self.lab.confirm(sha256(self.new).hexdigest(), healthy=False)
        self.assertEqual(BootLab(self.root).boot()[2], self.old)
        self.stage(self.new)
        (self.root / "pending").write_text('{"digest":"invalid","body":"00"}')
        self.assertEqual(BootLab(self.root).boot()[2], self.old)

    def test_confirmed_trial_survives_restart(self):
        self.stage(self.new)
        phase, digest, data = self.lab.boot()
        self.assertEqual((phase, data), ("trial", self.new))
        with self.assertRaises(UpdateError):
            self.lab.confirm(sha256(self.old).hexdigest(), healthy=True)
        self.lab.confirm(digest, healthy=True)
        self.assertEqual(BootLab(self.root).boot(), ("stable", digest, self.new))
