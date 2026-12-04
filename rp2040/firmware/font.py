"""Regenerate the embedded 6x10 font from the bundled DejaVu Sans."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

folder = Path(__file__).resolve().parent
font = ImageFont.truetype(str(folder.parents[1] / "assets/fonts/DejaVuSans.ttf"), 9)

with (folder / "font.inc").open("w", encoding="ascii", newline="\n") as out:
    out.write("/* DejaVu Sans, see assets/fonts/LICENSE-DejaVu.txt. */\n")
    for code in range(32, 256):
        image = Image.new("1", (6, 10))
        ImageDraw.Draw(image).text((0, -2), chr(code), font=font, fill=1)
        rows = [sum(image.getpixel((x, y)) << x for x in range(6)) for y in range(10)]
        out.write("    {" + ", ".join(f"0x{row:02x}" for row in rows) + "},\n")
