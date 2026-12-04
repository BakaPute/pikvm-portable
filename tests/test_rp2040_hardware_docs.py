"""Check both views of the revision C harness against the source PDFs and GPIO contract."""
import csv
import hashlib
import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
HARDWARE = ROOT / "docs/materiel/revision-c"


class RevisionCHarnessTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with (HARDWARE / "connexions.csv").open(encoding="utf-8", newline="") as file:
            cls.rows = list(csv.DictReader(file))
        cls.netlist = json.loads((HARDWARE / "netlist.json").read_text(encoding="utf-8"))
        cls.pins = {(row["repere"], row["broche"]): row for row in cls.rows}

    def test_published_pdfs_match_originals(self):
        digests = {
            "schema-revision-c-composants-peripheriques.pdf":
                "0a79f462a0da7b30ddadec470987d00a72f27477f23e817c55e10d95d8b4a8a0",
            "schema-simplifie-sombre-revision-c.pdf":
                "775742f2d59d2214121ce435ab2dccb4eedac410b37f1cf55d8e7da878380350",
        }
        for name, digest in digests.items():
            self.assertEqual(hashlib.sha256((HARDWARE / "sources" / name).read_bytes()).hexdigest(),
                             digest, name)

    def test_forward_and_reverse_views_agree(self):
        self.assertEqual(len(self.rows), len(self.pins), "duplicate physical or functional pin")
        reverse = {
            (node["repere"], node["broche"]): (net, node["statut"])
            for net, details in self.netlist["nets"].items() for node in details["bornes"]
        }
        self.assertEqual(sum(len(net["bornes"]) for net in self.netlist["nets"].values()), len(reverse))
        self.assertEqual(reverse, {pin: (row["net"], row["statut"])
                                   for pin, row in self.pins.items() if row["net"]})
        self.assertEqual({(pin["repere"], pin["broche"]) for pin in self.netlist["hors_faisceau"]},
                         {pin for pin, row in self.pins.items() if not row["net"]})
        for row in self.rows:
            if row["net"]:
                group = self.netlist["nets"][row["net"]]["bornes"]
                other = {f"{p['repere']}.{p['broche']}" for p in group
                         if (p["repere"], p["broche"]) != (row["repere"], row["broche"])}
                self.assertEqual(set(row["autres_bornes"].split(" | ")), other)

    def test_power_paths_polarity_and_conditional_links(self):
        required = {
            ("M1", "B-"): "BAT_CELL-", ("M1", "OUT-"): "GND",
            ("M1", "IN+"): "USB_VBUS", ("M2", "OUT+"): "5V_SYS",
            ("D1", "A"): "GATE_PWR", ("D1", "K"): "BTN",
            ("D2", "A"): "FAN_NEG", ("D2", "K"): "5V_SYS",
            ("U4", "BAT+"): "BAT_PROT+", ("J1", "A5"): "CC1", ("J1", "B5"): "CC2",
            ("U2", "USB_DP"): "USB_DP", ("U2", "USB_DM"): "USB_DM",
            ("R7", "1"): "PI_TX", ("R7", "2"): "RP_RX",
            ("R8", "1"): "PI_RX", ("R8", "2"): "RP_TX",
            ("R9", "1"): "PI_LIVE", ("R9", "2"): "RP_LIVE",
        }
        for transistor in ("Q1A", "Q1B", "Q1C", "Q1D"):
            required.update({(transistor, "1"): "GATE_PWR", (transistor, "2"): "BAT_PROT+",
                             (transistor, "3"): "BAT_SW+"})
        for pin, net in required.items():
            self.assertEqual(self.pins[pin]["net"], net, pin)
        for option in ("R10", "R11", "R12", "R13", "U4"):
            self.assertEqual({p["statut"] for p in self.rows if p["repere"] == option and p["net"]},
                             {"conditionnel"})
        self.assertEqual(self.pins[("M1", "IN-")]["statut"], "conditionnel")
        self.assertFalse(self.pins[("U2", "J8.1")]["net"])
        for pin in ("VCC", "GND", "QST", "ALT"):
            self.assertFalse(self.pins[("U4", pin)]["net"], pin)
        for pin, net in enumerate(("USB_VBUS", "USB_DM", "USB_DP", "GND"), 1):
            row = self.pins[("J1", f"DAOKAI.{pin}")]
            self.assertEqual(row["net"], net)
            self.assertEqual(row["statut"], "alternative à confirmer")
        self.assertFalse(self.pins[("J1", "DAOKAI.CC")]["net"])

    def test_documented_gpio_match_firmware_and_pi_boot(self):
        header = (ROOT / "rp2040/firmware/board.h").read_text(encoding="utf-8")
        bindings = {"PI_TX": "RP_TX", "PI_RX": "RP_RX", "POWER_HOLD": "POWER_HOLD",
                    "ENCODER_A": "ENC_A", "ENCODER_B": "ENC_B", "BUTTON": "BTN_SENSE",
                    "SDA": "SDA", "SCL": "SCL", "FAN_PWM": "FAN_PWM", "PI_LIVE": "RP_LIVE"}
        for symbol, net in bindings.items():
            match = re.search(rf"\b{symbol}\s*=\s*(\d+)\b", header)
            self.assertIsNotNone(match, symbol)
            gpio = int(match.group(1))
            self.assertEqual(self.pins[("U1", f"P1.{gpio + 1}")]["net"], net, symbol)

        config = (ROOT / "rp2040/pi/config.txt.example").read_text(encoding="utf-8")
        overlay = next(line for line in config.splitlines() if line.startswith("dtoverlay=gpio-poweroff,"))
        options = dict(option.split("=", 1) for option in overlay.split(",")[1:])
        self.assertEqual(self.pins[("U2", "J8.11")]["nom"], "GPIO" + options["gpiopin"])
        self.assertNotIn("active_low", options)
        self.assertEqual((options["active_delay_ms"], options["inactive_delay_ms"]), ("100", "100"))
