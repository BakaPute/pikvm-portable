#!/usr/bin/env python3
"""Assemble ecran_rp2040.py et les polices Spleen (BSD-2) en une application APP32."""
import ast
import base64
import io
import keyword
import re
import sys
import tokenize
import unicodedata
from collections import Counter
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


LETTERS = 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'
KEEP = {'run', 'main', 'VER'}  # Lus de l'extérieur : chargeur, version précédente, service


def shorten(source):
    """Associe un nom court à chaque nom interne : {(ligne, colonne): nom}."""
    tree = ast.parse(source)
    tokens = [t for t in tokenize.generate_tokens(io.StringIO(source).readline) if t.type not in (tokenize.COMMENT, tokenize.NL)]
    imported = {(a.asname or a.name) for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    texts = {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)}
    keywords = {(n.lineno, n.col_offset) for n in ast.walk(tree) if isinstance(n, ast.keyword)}
    attributes, names = [], []
    for i, token in enumerate(tokens):
        if token.type != tokenize.NAME or keyword.iskeyword(token.string) or token.start in keywords:
            continue
        if tokens[i-1].string == '.':
            if tokens[i-2].string == 'G':
                attributes.append(token)
        else:
            names.append(token)

    def bound(nodes):
        out = set()
        for node in nodes:
            for n in ast.walk(node):
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                    out.add(n.id)
                elif isinstance(n, ast.arg):
                    out.add(n.arg)
                elif isinstance(n, (ast.FunctionDef, ast.ExceptHandler)) and n.name:
                    out.add(n.name)
        return out - imported

    def assign(group, wanted, taken, pool, result):
        count = Counter(t.string for t in group if t.string in wanted)
        free = (n for n in pool if n not in taken)
        for name, _ in sorted(count.items(), key=lambda x: (-x[1], x[0])):
            result[name] = next(free)

    pairs = [x + y for x in LETTERS for y in LETTERS + '0123456789' if not keyword.iskeyword(x + y)]
    known = {t.string for t in names}
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
    top = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    top |= bound([n for n in tree.body if not isinstance(n, (ast.FunctionDef, ast.ClassDef))])
    wide, fields, out = {}, {}, {}
    # Globales : deux lettres. Locales : une seule, donc jamais de conflit entre les deux.
    assign(names, {n for n in top - KEEP - imported if len(n) > 2}, known, pairs, wide)
    assign(attributes, {t.string for t in attributes} - texts, texts, [*LETTERS, *pairs], fields)
    for token in attributes:
        out[token.start] = fields.get(token.string, token.string)
    for token in names:
        out[token.start] = wide.get(token.string, token.string)
    for function in functions:
        inside = [t for t in names if function.lineno <= t.start[0] <= function.end_lineno]
        mine = bound([function]) - {function.name}
        local = {}
        assign(inside, mine, {t.string for t in inside} - mine, [*LETTERS, *pairs[::-1]], local)
        assert not set(local.values()) & set(wide.values())
        for token in inside:
            if token.string in local:
                out[token.start] = local[token.string]
    return out


def shrink(source):
    """Retire commentaires et espaces, abrège les noms, regroupe les instructions simples."""
    short = shorten(source)
    lines, line, depth = [], '', 0
    word = re.compile(r'\w')
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.INDENT:
            depth += 1
        elif token.type == tokenize.DEDENT:
            depth -= 1
        elif token.type == tokenize.NEWLINE:
            lines.append((depth, line))
            line = ''
        elif token.type not in (tokenize.COMMENT, tokenize.NL, tokenize.ENDMARKER):
            piece = short.get(token.start, token.string)
            if line and word.match(line[-1]) and word.match(piece[0]):
                line += ' '
            line += piece
    block = re.compile(r'(if|elif|else|for|while|try|except|finally|with|def|class)\b')
    out, i = [], 0
    while i < len(lines):
        depth, line = lines[i]
        i += 1
        if line[0] != '@':
            head = bool(block.match(line))
            level = depth + head
            end = i
            while end < len(lines) and lines[end][0] == level and not block.match(lines[end][1]) and lines[end][1][0] != '@':
                end += 1
            # Un bloc ne tient sur la ligne de son en-tête que s'il n'a rien d'imbriqué.
            if not head or end == len(lines) or lines[end][0] < level:
                line += ';'.join(([] if head else ['']) + [text for _, text in lines[i:end]])
                i = end
        out.append(' '*depth + line)
    return '\n'.join(out) + '\n'


def same(source, small):
    """Vérifie que la version réduite est le même programme, aux noms près."""
    names = {}

    def walk(a, b, scope):
        assert type(a) is type(b), (a, b)
        if isinstance(a, list):
            assert len(a) == len(b)
            for x, y in zip(a, b):
                walk(x, y, scope)
        elif isinstance(a, ast.AST):
            if isinstance(a, ast.FunctionDef) and not scope:
                scope = a.name
                name('', a.name, b.name)
            for field in a._fields:
                x, y = getattr(a, field), getattr(b, field)
                if isinstance(a, ast.Attribute) and field == 'attr':
                    if isinstance(a.value, ast.Name) and a.value.id == 'G':
                        name('G.', x, y)
                    else:
                        assert x == y
                elif isinstance(a, (ast.Name, ast.arg, ast.FunctionDef, ast.ClassDef, ast.ExceptHandler)) and field in ('id', 'arg', 'name') and x:
                    if not (isinstance(a, ast.FunctionDef) and x == scope):
                        name(scope, x, y)
                elif isinstance(a, ast.Nonlocal):
                    for old, new in zip(x, y):
                        name(scope, old, new)
                else:
                    walk(x, y, scope)
        else:
            assert a == b, (a, b)

    def name(scope, old, new):
        assert names.setdefault((scope, old), new) == new, (scope, old, new)
        assert names.setdefault((scope, None, new), old) == old, (scope, old, new)

    walk(ast.parse(source), ast.parse(small), '')
    # Un nom global garde la même traduction dans toutes les fonctions.
    tops = {n.name for n in ast.parse(source).body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    tops |= {k[1] for k in names if len(k) == 2 and k[0] == ''}
    tree = {n.name: n for n in ast.parse(source).body if isinstance(n, ast.FunctionDef)}
    for (scope, old, *rest), new in names.items():
        if rest or scope in ('', 'G.') or old not in tops:
            continue
        local = any((isinstance(n, ast.Name) and n.id == old and isinstance(n.ctx, ast.Store)) or (isinstance(n, ast.arg) and n.arg == old)
                    for n in ast.walk(tree[scope]))
        assert local or names[('', old)] == new, (scope, old, new)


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
    small = shrink(source)
    same(source, small)
    data = ('# PIKVM-APP32\n' + small).encode()
    assert len(data) <= 32768, len(data)
    compile(data, 'ecran', 'exec')
    return data


if __name__ == '__main__':
    Path(sys.argv[2]).write_bytes(build(Path(sys.argv[1])))
    print(Path(sys.argv[2]).stat().st_size, 'octets')
