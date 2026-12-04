"""Wrap the Pico SDK's flash BIN, including boot2, in RP2040 UF2 blocks."""
import struct
import sys
from pathlib import Path


def encode(binary):
    if not 256 <= len(binary) <= 2088960:
        raise ValueError("Invalid RP2040 flash payload size")
    count = (len(binary) + 255) // 256
    for index in range(count):
        data = binary[index * 256:(index + 1) * 256]
        yield (struct.pack("<8I", 0x0A324655, 0x9E5D5157, 0x2000,
                           0x10000000 + 256 * index, 256, index, count, 0xE48BFF56)
               + data.ljust(476, b"\0") + struct.pack("<I", 0x0AB16F30))


if __name__ == "__main__":
    source, output = map(Path, sys.argv[1:])
    output.write_bytes(b"".join(encode(source.read_bytes())))
