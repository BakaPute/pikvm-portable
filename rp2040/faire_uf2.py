"""Fabrique le fichier unique à déposer sur un RP2040 neuf.

    pip install littlefs-python==0.19.2
    python3 rp2040/faire_uf2.py

Écrit pi/ecran-rp2040.py (l'application, envoyée aussi par la page web) et
rp2040/pikvm-portable-rp2040.uf2 (MicroPython + chargeur + application).
"""
import struct
from pathlib import Path

import littlefs

from construire import build

HERE = Path(__file__).resolve().parent
FS_START, FS_BLOCKS = 0xA0000, 352  # Disque de MicroPython sur une flash de 2 Mo
FAMILY = 0xE48BFF56  # RP2040


def disk(files):
    fs = littlefs.LittleFS(block_size=4096, block_count=FS_BLOCKS, prog_size=256, read_size=32,
                           cache_size=1024, lookahead_size=32, disk_version=0x00020000)
    for name, data in files.items():
        with fs.open(name, 'wb') as file:
            file.write(data)
    return bytes(fs.context.buffer)


def uf2(parts):
    """Pages de 256 octets ; les secteurs vides restent absents."""
    pages = []
    for start, data in parts:
        for at in range(0, len(data), 4096):
            sector = data[at:at + 4096].ljust(4096, b'\xff')
            if sector.strip(b'\xff'):
                pages += [(start + at + i, sector[i:i + 256]) for i in range(0, 4096, 256)]
    return b''.join(struct.pack('<8I', 0x0A324655, 0x9E5D5157, 0x2000, 0x10000000 + address, 256, i, len(pages), FAMILY)
                    + page.ljust(476, b'\0') + struct.pack('<I', 0x0AB16F30) for i, (address, page) in enumerate(pages))


if __name__ == '__main__':
    app = build(HERE / 'polices')
    (HERE.parent / 'pi' / 'ecran-rp2040.py').write_bytes(app)
    python = (HERE / 'micropython-1.24.1.bin').read_bytes()
    assert len(python) <= FS_START
    data = uf2([(0, python), (FS_START, disk({'main.py': (HERE / 'main.py').read_bytes(), 'active32.py': app}))])
    (HERE / 'pikvm-portable-rp2040.uf2').write_bytes(data)
    print(f'Application : {len(app)} octets sur 32768. UF2 : {len(data) // 1024} Ko')
