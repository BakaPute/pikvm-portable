"""Add Portable OS shortcuts to the installed native PiKVM index."""
import argparse
from pathlib import Path


ANCHOR = b'        <div id="app-keyboard-warning">'
LINKS = b"""        <!-- Portable OS shortcuts -->
        <p id="portable-os-shortcuts" class="text">
          <a href="/extras/portable-os/">Portable OS</a>
          &nbsp; | &nbsp;
          <a href="/extras/portable-os/#settings">Param&egrave;tres</a>
        </p>
"""


def render(source):
    if LINKS in source:
        return source
    if source.count(ANCHOR) != 1 or b'id="portable-os-shortcuts"' in source:
        raise ValueError("Le point d’insertion de l’index natif est introuvable ou modifié.")
    return source.replace(ANCHOR, LINKS + ANCHOR)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_bytes(render(args.index.read_bytes()))
