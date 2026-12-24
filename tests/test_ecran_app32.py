import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parents[1] / 'scripts')]
from test_v34_virtual_board import Board  # noqa: E402
from build_ecran_app32 import build  # noqa: E402

FONT = Path(__file__).parents[2] / 'kvmd/kvmd/apps/oled/fonts/ProggySquare.ttf'


class Screen(Board):
    def __init__(self, flash):
        super().__init__(flash)
        self.ram = bytearray(1024)
        self.page = 0

    def writeto(self, addr, packet):
        if packet[0] == 0 and packet[1] == 0x21:
            self.page = packet[5]
        elif packet[0] == 0x40:
            self.ram[self.page * 128:(self.page + 1) * 128] = packet[1:]
        return len(packet)


@unittest.skipUnless(FONT.exists(), 'dépôt kvmd absent')
class EcranTests(unittest.TestCase):
    def run_board(self, until, extra=()):
        booted = []
        with tempfile.TemporaryDirectory() as directory:
            board = Screen(Path(directory))
            events = []
            for t in range(0, until, 100):
                events += [(t, 'PING3X', ',192.168.240.99,5,452,156,389,-/READY'),
                           (t + 20, 'ECRAN32', ',pikvm,wlan0,0d 1h 5m')]
            events = sorted(events + list(extra) + [(until, 'end', 0)], key=lambda e: e[0])
            board.run(events, app=build(FONT).decode(), external=1,
                      boot_ok=lambda: booted.append(1))
        self.assertEqual(booted, [])
        return board

    def test_pixels_match_pikvm_rendering(self):
        board = self.run_board(1800)
        font = ImageFont.truetype(str(FONT), 16)
        got = Image.new('1', (128, 64))
        for x in range(128):
            for y in range(64):
                got.putpixel((x, y), board.ram[y // 8 * 128 + x] >> (y % 8) & 1)
        matches = []
        for beat in '/-\\|':
            ref = Image.new('1', (128, 64))
            ImageDraw.Draw(ref).multiline_text(
                (0, 0), 'pikvm\n192.168.240.99\niface: wlan0\ntemp: 45.2\xb0C\n'
                f'cpu: 5% mem: 40%\n({beat} ?) 0d 1h 5m', font=font, fill=1, spacing=2)
            matches.append(ref.tobytes() == got.tobytes())
            if ref.tobytes() == got.tobytes():
                got.resize((512, 256)).save('/tmp/ecran.png')
        self.assertIn(True, matches)

    def test_shutdown_sequence_still_cuts(self):
        seq = [(1000, 'ARM32', ''), (1400, 11, 1), (1500, 11, 0), (1600, 11, 1)]
        self.assertTrue(self.run_board(2200, seq).cut)
        self.assertFalse(self.run_board(2200, seq[1:]).cut)


if __name__ == '__main__':
    unittest.main()
