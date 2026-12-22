"""Build a one-boot APP32 trial with the RC13.2 UI driven by the RP2040."""
import argparse
import base64
from pathlib import Path

from build_oled_app32 import build as build_raster_trial
from pikvm_oled_app32 import PAGES, pack_pages
from pikvm_oled_ui import render_list, render_status


LOCAL_PAGES = PAGES[:8]


def encode_raster(raw):
    """Encode the monochrome backgrounds with byte runs and literal spans."""
    out = bytearray()
    offset = 0
    while offset < len(raw):
        run = offset + 1
        while run < min(len(raw), offset + 128) and raw[run] == raw[offset]:
            run += 1
        if run - offset >= 3:
            out.extend((127 + run - offset, raw[offset]))
            offset = run
        else:
            end = run
            while end < min(len(raw), offset + 128):
                if end + 2 < len(raw) and raw[end] == raw[end + 1] == raw[end + 2]:
                    break
                end += 1
            out.append(end - offset - 1)
            out.extend(raw[offset:end])
            offset = end
    return base64.b64encode(out).decode("ascii")


def build():
    source = build_raster_trial().decode("utf-8")
    implementation = Path(__file__).with_name("oled_local_app32.py").read_text(encoding="utf-8")
    items = [{"name": title, "icon": icon} for _, title, icon in LOCAL_PAGES]
    rasters = []
    for index, (page, _, _) in enumerate(LOCAL_PAGES):
        status = render_status(page, {}, {}).image
        menu = render_list("Menu", items, index, {}, "Tourner / appuyer").image
        rasters.append(tuple(encode_raster(pack_pages(image)) for image in (status, menu)))

    def replace(old, new):
        nonlocal source
        if source.count(old) != 1:
            raise ValueError(f"APP32 anchor changed: {old!r}")
        source = source.replace(old, new)

    replace("def run(hold,boot_ok,external,sha):", implementation + f"""

def artwork():
    from binascii import a2b_base64
    def expand(encoded):
        result = bytearray()
        data = a2b_base64(encoded)
        i = 0
        while i < len(data):
            token = data[i]
            i += 1
            if token < 128:
                count = token + 1
                result.extend(data[i:i+count])
                i += count
            else:
                result.extend(bytes((data[i],)) * (token - 127))
                i += 1
        return bytes(result)
    return tuple(tuple(expand(part) for part in page) for page in {rasters!r})

def run(hold,boot_ok,external,sha):""")
    replace("    paint_seq = None", """    paint_seq = None
    local = LocalOLED(diff, lambda raw, w, h: framebuf.FrameBuffer(raw, w, h, framebuf.MONO_VLSB),
                      artwork())
    snapshot = None
    snapshot_id = 0
    snapshot_page = 0
    snapshot_offset = 0
    snapshot_at = now()
    snapshot_next = now()""")
    start = source.index("        if op == 'OLEDCAP32':")
    stop = source.index("        if op=='INFO32':", start)
    replace(source[start:stop], """        if op == 'OLEDLOCAL32':
            if oled is not None and external == 1:
                reply('OLEDLOCALOK32,'+seq)
            return
        if op == 'OLEDINFO32' and len(parts) == 6:
            local.network = tuple(binascii.unhexlify(value).decode() for value in parts[2:])
            return
""")
    replace("            position = (-delta)//4", """            position = (-delta)//4
        # Encoder and display tick locally before any UART parsing or host data.
        left = local.navigate(t, position, stable)
        linked = last is not None and diff(t,last)<4000
        priority = (deadline is not None or transfer is not None or live.value()
                    or linked and hint not in ('WAIT','READY'))
        if oled is not None and not priority:
            try:
                local.draw(left, data, info if last is not None else ('','',''), linked)
                done = local.step(oled, cmd, send)
                if done and snapshot is None and diff(t,snapshot_at)>=1000:
                    snapshot_id = (snapshot_id + 1) & 0xffffffff
                    snapshot = bytes(local.sent)
                    snapshot_page = 99 if local.menu else local.page
                    snapshot_offset = 0
                    snapshot_at = t
                if snapshot is not None and diff(t,snapshot_next)>=25 and not uart.any():
                    block = binascii.hexlify(snapshot[snapshot_offset:snapshot_offset+32]).decode()
                    reply('OLEDMIR32,%08x,%d,%d,%s'%(snapshot_id,snapshot_page,snapshot_offset,block))
                    snapshot_offset += 32
                    snapshot_next = t
                    if snapshot_offset==1024:
                        snapshot = None
            except (OSError, ValueError, TypeError, MemoryError):
                oled = None
                local.invalid = True
        elif priority:
            snapshot = None
            if not local.invalid:
                cache = [None]*8
            local.invalid = True""")
    # Display on once after the inherited controller init, even before a Pi link.
    replace("                oled = init()\n                cache", """                oled = init()
                if oled is not None:
                    try:
                        cmd(oled,0xaf)
                    except OSError:
                        oled = None
                    local.invalid = True
                cache""")
    # The archived text-rendering loop still owns transfer/shutdown priority.
    start = source.index("            if oled is not None:\n                try:\n                    graphic")
    stop = source.index("            if stable:", start)
    replace(source[start:stop], """            if oled is not None and priority:
                try:
                    show(lines)
                except OSError:
                    oled = None
""")
    payload = source.encode("utf-8")
    if len(payload) > 32768:
        raise ValueError(f"APP32 image too large: {len(payload)}")
    compile(payload, "oled-local32.py", "exec")
    return payload


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_bytes(build())
