"""Build a one-boot OLED trial from the archived V3.4 application."""
import argparse
import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "rp2040/bench/micropython-v34/PiKVM_V3_4.py"


def build():
    tree = ast.parse(ARCHIVE.read_bytes())
    apps = next(node.value for node in tree.body if isinstance(node, ast.Assign)
                and any(isinstance(target, ast.Name) and target.id == "apps"
                        for target in node.targets))
    src = next(value.func.value.value for key, value in zip(apps.keys, apps.values)
               if key.value == "v34")

    def replace(old, new):
        nonlocal src
        if src.count(old) != 1:
            raise ValueError(f"V3.4 anchor changed: {old!r}")
        src = src.replace(old, new)

    replace("    boot_ok()\n", """    # Leave trial32.py unconfirmed. The loader keeps the previous active32.py.
    # There is deliberately no UART promotion or reset command.
""")
    replace("    def update(parts):", """    image = bytearray()
    image_at = None
    paint = None
    paint_page = 0
    paint_seq = None

    def update(parts):""")
    replace("        nonlocal transfer, deadline", """        nonlocal transfer, deadline, paint, paint_page, paint_seq
        nonlocal image_at
""".rstrip())
    replace("        if op=='INFO32':", """        if op == 'OLEDCAP32':
            if oled is not None and external == 1:
                reply('OLEDYES32,'+seq)
            return
        if op in ('OLED32', 'OLEDEND32'):
            if oled is None or transfer is not None or deadline is not None or live.value():
                return
            if hint not in ('WAIT', 'READY') or paint_page < 8 and paint is not None:
                return
            if op == 'OLED32' and len(parts) == 4:
                offset = int(parts[2])
                block = binascii.unhexlify(parts[3])
                if offset == 0:
                    del image[:]
                if offset == len(image) and offset < 1024 and len(block) == 32:
                    image.extend(block)
            elif (op == 'OLEDEND32' and len(parts) == 3 and len(image) == 1024
                  and sha(image) == parts[2]):
                paint = bytes(image)
                paint_page = 0
                paint_seq = seq
                image_at = now()
                del image[:]
            return
        if op=='INFO32':""")
    replace('''                try:
                    first = cache[0] is None
                    show(lines)
                    if first:
                        cmd(oled,0xaf)
                except OSError:
                    oled=None''', '''                try:
                    graphic = (online and image_at is not None and diff(t,image_at)<5000
                               and deadline is None and transfer is None and not live.value()
                               and hint in ('WAIT','READY'))
                    if graphic:
                        if paint_page < 8:
                            i = paint_page
                            packet[1:] = paint[i*128:(i+1)*128]
                            cmd(oled,0x21,0,127,0x22,i,i)
                            send(oled,packet)
                            cache[i] = None
                            paint_page += 1
                            if paint_page == 8:
                                cmd(oled,0xaf)
                                reply('OLEDOK32,'+paint_seq)
                    else:
                        image_at = None
                        paint = None
                        first = cache[0] is None
                        show(lines)
                        if first:
                            cmd(oled,0xaf)
                except OSError:
                    oled=None
                    image_at=None
                    paint=None''')
    # Paint at most one page per ordinary loop pass, rather than one per 120 ms.
    replace("        if draw is None or diff(t,draw)>=120:", """        if (draw is None or diff(t,draw)>=120 or
                paint is not None and paint_page<8):""")
    payload = src.encode("utf-8")
    assert len(payload) <= 32768 and payload.startswith(b"# PIKVM-APP32\n")
    compile(payload, "oled-trial32.py", "exec")
    return payload


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_bytes(build())


if __name__ == "__main__":
    main()
