"""Démarre le fichier UF2 publié sur un RP2040 émulé et vérifie l'essentiel.

    cd tests/emulateur && npm install && python3 essai.py
"""
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

from ctl import Ctl

HERE = Path(__file__).resolve().parent
UF2 = HERE.parents[1] / 'rp2040' / 'pikvm-portable-rp2040.uf2'


def flash_image(path):
    image = bytearray(b'\xff' * (2 << 20))
    data = UF2.read_bytes()
    for at in range(0, len(data), 512):
        block = data[at:at + 512]
        start, end, _, address, size = struct.unpack('<5I', block[:20])
        assert (start, end, struct.unpack('<I', block[508:])[0]) == (0x0A324655, 0x9E5D5157, 0x0AB16F30)
        image[address - 0x10000000:address - 0x10000000 + size] = block[32:32 + size]
    path.write_bytes(image)


def check(name, okay):
    print('ok  ' if okay else 'ÉCHEC', name, flush=True)
    if not okay:
        sys.exit(1)


image = HERE / 'essai.img'
flash_image(image)
node = subprocess.Popen(['node', 'emu.mjs', str(image), '7010', '7011'], cwd=HERE)
try:
    for _ in range(50):
        try:
            c = Ctl(7011)
            break
        except OSError:
            time.sleep(0.2)
    pi = socket.create_connection(('127.0.0.1', 7010))
    pi.settimeout(60)
    seen = b''
    while b'\x01N' not in seen or b'\n' not in seen[seen.index(b'\x01N'):]:
        seen += pi.recv(200)
    print('    bonjour du RP2040 après', c()['ms'], 'ms :', seen[seen.index(b'\x01N'):][:8])
    c.wait(1500)
    state = c()
    check('écran allumé', state['on'] and any(bytes.fromhex(state['ram'])))
    check('alimentation maintenue', state['cut'] is None)
    # Une version qui ne sait plus recevoir la suivante ne pourrait plus être réparée par le Pi.
    line = b'BEGIN32,00000001,1000,' + b'a' * 64
    pi.sendall(line + b'*%02X\n' % (sum(line) & 255))
    seen, line = b'', b'CANCEL32,00000002'
    while b'OK32,00000001' not in seen:
        seen += pi.recv(200)
    pi.sendall(line + b'*%02X\n' % (sum(line) & 255))
    while b'OK32,00000002' not in seen:
        seen += pi.recv(200)
    check('mise à jour acceptée', True)
    if len(sys.argv) > 1:
        c.shot(sys.argv[1])
    # Sans Pi, un appui de 3 s propose de couper ; rien ne se coupe sans confirmation.
    c(down=1)
    c.wait(3600)
    c(up=1)
    c.wait(800)
    check('pas de coupure sans confirmation', c()['cut'] is None)
    c(rot=1)
    c.wait(500)
    c(press=80)
    c.wait(1500)
    check('coupure après confirmation', c()['cut'] is not None)
finally:
    node.kill()
    image.unlink()
