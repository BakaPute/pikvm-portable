#!/usr/bin/env python3
"""Assemble ecran_rp2040.py et les polices Spleen (BSD-2) en une application APP32."""
import base64
import io
import re
import sys
import tokenize
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'pi'))
from ecran_texte import EXTRA  # noqa: E402


def bdf(path):
    glyphs, code, rows = {}, None, None
    for line in open(path, encoding='latin-1'):
        if line.startswith('ENCODING'):
            code = int(line.split()[1])
        elif line.startswith('BBX'):
            width, height = map(int, line.split()[1:3])
        elif line.startswith('BITMAP'):
            rows = []
        elif line.startswith('ENDCHAR'):
            glyphs[code], rows = rows, None
        elif rows is not None:
            rows.append(int(line, 16) >> (-width % 8))
    return glyphs, width, height


def pack(font, chars, extra=None):
    glyphs, width, height = font
    pages, out = (height + 7) // 8, bytearray()
    for char in chars:
        rows = (extra or {}).get(char) or glyphs[ord(char)]
        for page in range(pages):
            for x in range(width):
                out.append(sum((rows[y] >> (width - 1 - x) & 1) << (y % 8) for y in range(page * 8, min(height, page * 8 + 8))))
    return base64.b64encode(out).decode()


def accents(font):
    """Spleen 5x8 n'a pas de lettres accentuées : on les compose."""
    glyphs = font[0]
    marks = {'́': (2, 4), '̀': (8, 4), '̂': (4, 10), '̈': (0, 10)}
    tops = {'́': 6, '̀': 12, '̂': 14, '̈': 10}
    out = {'°': (0, 12, 18, 12, 0, 0, 0, 0), '«': (0, 0, 5, 10, 5, 0, 0, 0), '»': (0, 0, 20, 10, 20, 0, 0, 0), '·': (0, 0, 0, 4, 0, 0, 0, 0)}
    for char in EXTRA:
        parts = unicodedata.normalize('NFD', char)
        if len(parts) != 2:
            continue
        base, mark = parts
        rows = list(glyphs[ord(base)])
        if mark == '̧':
            rows[7] = 4
        elif base.isupper():
            rows = [tops[mark], 0, *rows[1:4], *rows[5:7], 0]
        else:
            if base == 'i':
                rows[1] = 0
            rows[0:2] = marks[mark]
        out[char] = tuple(rows)
    return out


def shrink(source):
    """Retire commentaires et espaces inutiles, abrège les noms internes."""
    tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    count = {}
    for before, token in zip(tokens, tokens[1:]):
        # Nos noms : fonctions, variables globales et attributs de G.
        if token.type == tokenize.NAME and len(token.string) > 3 and before.string in ('def', 'G.'):
            count[token.string] = 0
    for one, two, three in zip(tokens, tokens[1:], tokens[2:]):
        if one.string == 'G' and two.string == '.' and len(three.string) > 2:
            count[three.string] = 0
    for name in ('run', 'main', 'value', 'update', 'promote', 'first', 'holdable'):
        count.pop(name, None)
    for token in tokens:
        if token.type == tokenize.NAME and token.string in count:
            count[token.string] += len(token.string) - 2
    short, letters = {}, 'abcdefghijklmnopqrstuvwxyz'
    names = {t.string for t in tokens if t.type == tokenize.NAME}
    free = (x + y for x in letters for y in letters + '0123456789' if x + y not in names | {'as', 'if', 'in', 'is', 'or', 'do'})
    for name in sorted(count, key=count.get, reverse=True):
        short[name] = next(free)
    out, line, depth = [], '', 0
    word = re.compile(r'\w')
    for token in tokens:
        if token.type == tokenize.INDENT:
            depth += 1
        elif token.type == tokenize.DEDENT:
            depth -= 1
        elif token.type == tokenize.NEWLINE:
            out.append(line)
            line = ''
        elif token.type not in (tokenize.COMMENT, tokenize.NL, tokenize.ENDMARKER):
            piece = short.get(token.string, token.string) if token.type == tokenize.NAME else token.string
            if not line:
                line = ' ' * depth
            if line and word.match(line[-1]) and word.match(piece[0]):
                line += ' '
            line += piece
    return '\n'.join(out) + '\n'


def build(fonts):
    ascii_ = ''.join(map(chr, range(32, 127)))
    draw6 = {'⌫': (0, 0, 0, 4, 12, 31, 63, 31, 12, 4, 0, 0), '→': (0, 0, 0, 0, 4, 2, 63, 2, 4, 0, 0, 0),
             '←': (0, 0, 0, 0, 8, 16, 63, 16, 8, 0, 0, 0), '…': (0, 0, 0, 0, 0, 0, 0, 0, 42, 0, 0, 0),
             '€': (0, 0, 14, 16, 60, 16, 60, 16, 14, 0, 0, 0), '↑': (0, 0, 4, 14, 21, 4, 4, 4, 4, 0, 0, 0),
             '↓': (0, 0, 4, 4, 4, 4, 21, 14, 4, 0, 0, 0), '●': (0, 0, 0, 12, 30, 30, 30, 12, 0, 0, 0, 0)}
    draw5 = {'⌫': (0, 4, 12, 31, 12, 4, 0, 0), '→': (0, 4, 2, 31, 2, 4, 0, 0), '←': (0, 4, 8, 31, 8, 4, 0, 0),
             '…': (0, 0, 0, 0, 0, 21, 0, 0), '€': (0, 6, 8, 28, 8, 6, 0, 0), '↑': (0, 4, 14, 21, 4, 4, 0, 0),
             '↓': (0, 4, 4, 21, 14, 4, 0, 0), '●': (0, 0, 14, 14, 14, 0, 0, 0)}
    small = bdf(fonts / 'spleen-5x8.bdf')
    draw5.update(accents(small))
    source = (HERE / 'ecran_rp2040.py').read_text()
    big = bdf(fonts / 'spleen-12x24.bdf')
    for key, value in (('F6', pack(bdf(fonts / 'spleen-6x12.bdf'), ascii_ + EXTRA, draw6)),
                       ('F5', pack(small, ascii_ + EXTRA, draw5)),
                       ('F12', pack(big, '0123456789%:.,V-h '))):
        assert source.count(f'@@{key}@@') == 1
        source = source.replace(f'@@{key}@@', value)
    data = ('# PIKVM-APP32\n' + shrink(source)).encode()
    assert len(data) <= 32768, len(data)
    compile(data, 'ecran', 'exec')
    return data


if __name__ == '__main__':
    Path(sys.argv[2]).write_bytes(build(Path(sys.argv[1])))
    print(Path(sys.argv[2]).stat().st_size, 'octets')
