#!/bin/bash
# Produit le fichier unique portable-web.sh
set -euo pipefail
cd "$(dirname "$0")"
{ cat install.in.sh; tar --sort=name --mtime=@0 --owner=0 --group=0 -cf - manifest.yaml nginx.ctx-server.conf theme.css LISEZMOI.md web | gzip -n | base64; } > "${1:-portable-web.sh}"
