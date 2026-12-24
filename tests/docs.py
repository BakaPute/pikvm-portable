"""Liens internes, ancres, images et correspondance français / anglais."""
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAIRS = [('README.md', 'README.en.md')] + list(zip(
    [f'docs/fr/{n}.md' for n in ('1-materiel', '2-installation', '3-utilisation', '4-fonctionnement', '5-depannage', '6-modules', '7-historique')],
    [f'docs/en/{n}.md' for n in ('1-hardware', '2-installation', '3-usage', '4-how-it-works', '5-troubleshooting', '6-modules', '7-history')]))
errors = []


def text(path):
    return re.sub(r'```.*?```', '', (ROOT / path).read_text(), flags=re.S)


def anchors(path):
    found = set()
    for title in re.findall(r'^#+ (.+)$', text(path), re.M):
        slug = ''.join(c for c in unicodedata.normalize('NFC', title.lower()) if c.isalnum() or c in ' -_')
        found.add(slug.strip().replace(' ', '-'))
    return found


for page in [p for pair in PAIRS for p in pair] + ['AGENTS.md']:
    body = text(page)
    for link in re.findall(r'\]\(([^)\s]+)\)', body) + re.findall(r'src="([^"]+)"', body):
        if re.match(r'https?:', link) or re.search(r'(^|/)(tree|commits)/', link):
            continue
        target, _, anchor = link.partition('#')
        file = (ROOT / page).parent / target if target else ROOT / page
        if not file.exists():
            errors.append(f'{page} : {link} introuvable')
        elif anchor and anchor not in anchors(file.resolve().relative_to(ROOT)):
            errors.append(f'{page} : ancre {link} introuvable')
for fr, en in PAIRS:
    for name, pattern in (('titres', r'^#+ '), ('lignes de tableau', r'^\|'), ('cases', r'^- \[ \]')):
        a, b = (len(re.findall(pattern, text(p), re.M)) for p in (fr, en))
        if a != b:
            errors.append(f'{fr} et {en} : {a} et {b} {name}')
print('\n'.join(errors) or f'{len(PAIRS) * 2} pages vérifiées')
sys.exit(bool(errors))
