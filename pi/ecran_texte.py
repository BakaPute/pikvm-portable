"""Alphabet de l'écran : un octet par caractère, accents français compris."""
import unicodedata

EXTRA = '⌫→…éàèâêëäîïôöùûüçÉÈÊÀÂÎÔÛÇ°«»·€←↑↓●'
_TABLE = {**{chr(c): c for c in range(32, 127)}, **{c: 128 + i for i, c in enumerate(EXTRA)},
          '’': 39, '‘': 39, '“': 34, '”': 34, 'œ': 'oe', 'Œ': 'OE', '–': 45, '—': 45, '\u00a0': 32, '\u202f': 32, '×': 120}


def encode(text, limit=None):
    out = bytearray()
    for char in unicodedata.normalize('NFC', str(text)):
        code = _TABLE.get(char)
        if code is None:
            plain = ''.join(c for c in unicodedata.normalize('NFKD', char) if 32 <= ord(c) < 127)
            out += plain.encode() or (b' ' if char.isspace() else b'?')
        elif isinstance(code, str):
            out += code.encode()
        else:
            out.append(code)
    return bytes(out[:limit])
