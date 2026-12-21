"""Model a future APP32 boot policy using only a temporary Linux directory."""
from hashlib import sha256
import json
import os


class UpdateError(ValueError):
    pass


class BootLab:
    limit = 32768

    def __init__(self, flash):
        self.flash = flash
        self.transfer = None

    def begin(self, size, digest):
        if not 1 <= size <= self.limit:
            raise UpdateError("invalid candidate size")
        self.transfer = size, digest, bytearray()

    def block(self, offset, data):
        if self.transfer is None:
            raise UpdateError("no open transfer")
        size, _, body = self.transfer
        if offset != len(body) or not 1 <= len(data) <= 32 or offset + len(data) > size:
            self.transfer = None
            raise UpdateError("invalid candidate block")
        body.extend(data)

    def finish(self):
        if self.transfer is None:
            raise UpdateError("no open transfer")
        size, digest, body = self.transfer
        self.transfer = None
        if len(body) != size or sha256(body).hexdigest() != digest or not body.startswith(b"# PIKVM-APP32\n"):
            raise UpdateError("incomplete or invalid candidate")
        compile(body, "candidate.py", "exec")
        staged = self.flash / "staging"
        staged.write_text(json.dumps({"digest": digest, "body": body.hex()}))
        os.replace(staged, self.flash / "pending")

    def _checked(self, name):
        image = json.loads((self.flash / name).read_text())
        body = bytes.fromhex(image["body"])
        if sha256(body).hexdigest() != image["digest"]:
            raise UpdateError("image integrity check failed")
        return image["digest"], body

    def boot(self):
        # A previous trial without confirmation signifies an interrupted or failed activation.
        trial = self.flash / "trial"
        if trial.exists():
            trial.unlink()
        pending = self.flash / "pending"
        if pending.exists():
            try:
                candidate = self._checked("pending")
            except (ValueError, KeyError, TypeError):
                pending.unlink()
            else:
                os.replace(pending, trial)
                return "trial", *candidate
        return "stable", *self._checked("stable")

    def confirm(self, digest, healthy):
        if not healthy or self._checked("trial")[0] != digest:
            raise UpdateError("trial not confirmed")
        os.replace(self.flash / "trial", self.flash / "stable")
