#!/usr/bin/env python3
"""V3.4 + écran d'origine PiKVM dessiné par le RP2040 (essai d'un seul démarrage)."""
import argparse
import ast
import base64
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / 'rp2040/bench/micropython-v34/PiKVM_V3_4.py'
CHARS = ''.join(map(chr, range(32, 127))) + '\xb0'


def glyphs(font_path):
    """7 colonnes de 16 bits par caractère, police ProggySquare de PiKVM."""
    font = ImageFont.truetype(str(font_path), 16)
    out = bytearray()
    for char in CHARS:
        image = Image.new('1', (7, 16))
        ImageDraw.Draw(image).text((0, 0), char, font=font, fill=1)
        for x in range(7):
            bits = sum(1 << y for y in range(16) if image.getpixel((x, y)))
            out += bits.to_bytes(2, 'little')
    return base64.b64encode(out).decode()


def build(font_path):
    tree = ast.parse(ARCHIVE.read_bytes())
    apps = next(n.value for n in tree.body if isinstance(n, ast.Assign)
                and getattr(n.targets[0], 'id', '') == 'apps')
    src = next(v.func.value.value for k, v in zip(apps.keys, apps.values) if k.value == 'v34')

    def replace(old, new):
        nonlocal src
        if src.count(old) != 1:
            raise ValueError(f'Ancre V3.4 modifiée : {old!r}')
        src = src.replace(old, new)

    # Sans boot_ok(), la V3.4 stable revient au démarrage suivant.
    replace('    boot_ok()\n', '')
    replace('    def update(parts):', f'''    font = binascii.a2b_base64('{glyphs(font_path)}')
    screen = bytearray(1024)
    sent = [None]*8
    host = vals = None
    host_at = 0
    beat = 0
    beat_at = now()
    drawn = None
    def text(row,line):
        y = row*11
        for i,ch in enumerate(line[:18]):
            n = ord(ch)-32
            if ch == '\\xb0':
                n = 95
            if not 0 <= n < 96:
                n = 31
            for c in range(7):
                k = (n*7+c)*2
                bits = (font[k] | font[k+1]<<8) << (y&7)
                p = y>>3
                while bits and p < 8:
                    screen[p*128+i*7+c] |= bits & 255
                    bits >>= 8
                    p += 1
    def compose():
        c,h,u,m = vals
        screen[:] = bytes(1024)
        temp = '?' if h == -400 else '%.1f\\xb0C' % (h/10)
        for row,line in enumerate((host[0], info[0], 'iface: '+host[1], 'temp: '+temp,
                'cpu: %d%% mem: %d%%' % (c, (u*100+m//2)//m if m else 0),
                '(%s ?) %s' % ('/-\\\\|'[beat], host[2]))):
            text(row,line)

    def update(parts):''')
    replace('        nonlocal transfer, deadline\n',
            '        nonlocal transfer, deadline, host, host_at\n')
    replace("        if op=='INFO32':", """        if op=='ECRAN32':
            if len(parts)==5:
                host = parts[2:]
                host_at = now()
            return
        if op=='INFO32':""")
    replace('                last = now()\n', '                vals = (c,h,u,m)\n                last = now()\n')
    replace('''                try:
                    first = cache[0] is None
                    show(lines)
                    if first:
                        cmd(oled,0xaf)
                except OSError:
                    oled=None''', '''                try:
                    if (online and host is not None and vals is not None
                            and diff(t,host_at)<10000 and deadline is None
                            and transfer is None and not live.value()
                            and not stable and hint in ('WAIT','READY')):
                        if diff(t,beat_at)>=500:
                            beat = (beat+1)&3
                            beat_at = t
                        key = (tuple(host),info[0],vals,beat)
                        if key != drawn:
                            drawn = key
                            compose()
                        # Une page modifiee au plus par passage.
                        for i in range(8):
                            page = bytes(screen[i*128:(i+1)*128])
                            if sent[i] != page:
                                cmd(oled,0x21,0,127,0x22,i,i)
                                send(oled,b'\\x40'+page)
                                sent[i] = page
                                cache[i] = None
                                cmd(oled,0xaf)
                                break
                    else:
                        sent = [None]*8
                        first = cache[0] is None
                        show(lines)
                        if first:
                            cmd(oled,0xaf)
                except OSError:
                    oled=None
                    sent = [None]*8''')
    payload = src.encode()
    if len(payload) > 32768:
        raise ValueError('Application trop grande')
    compile(payload, 'ecran-essai32.py', 'exec')
    return payload


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('font', type=Path, help='ProggySquare.ttf de kvmd')
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    args.output.write_bytes(build(args.font))
