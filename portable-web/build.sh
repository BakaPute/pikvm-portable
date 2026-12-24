#!/bin/bash
# Produit le fichier unique portable-web.sh
set -euo pipefail
cd "$(dirname "$0")"
stage=$(mktemp -d); trap 'rm -rf "${stage:?}"' EXIT
mkdir "$stage/portable"
cp -r manifest.yaml nginx.ctx-server.conf theme.css LISEZMOI.md api.py commun.py iso.py exfat.py ecran.py ecran_pages.py ecran_texte.py voyant.py ecran-rp2040.py rp2040/LICENCE-spleen.txt portable-api.service web "$stage/portable/"
cp -r modules/* "$stage/"
{ cat install.in.sh; tar -C "$stage" --sort=name --mtime=@0 --owner=0 --group=0 -cf - . | gzip -9n | base64; } > "${1:-portable-web.sh}"
