#!/bin/bash
# Vérifications rapides, sans matériel. Utilisées aussi par GitHub.
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONDONTWRITEBYTECODE=1

echo "Scripts"
bash -n install.sh; bash -n pi/build.sh; bash -n <(sed '/^__ARCHIVE__$/,$d' pi/install.in.sh)
python3 -m pyflakes pi/[a-df-z]*.py pi/exfat.py pi/ecran.py pi/ecran_pages.py pi/ecran_texte.py rp2040/construire.py rp2040/faire_uf2.py tests/*.py tests/emulateur/*.py
find pi -name '*.js' -print0 | while IFS= read -r -d '' file; do node --input-type=module --check < "$file"; done

echo "Fichiers du RP2040 à jour"
before=$(sha256sum pi/ecran-rp2040.py rp2040/pikvm-portable-rp2040.uf2)
python3 rp2040/faire_uf2.py
[ "$before" = "$(sha256sum pi/ecran-rp2040.py rp2040/pikvm-portable-rp2040.uf2)" ] || { echo "Relance python3 rp2040/faire_uf2.py et ajoute le résultat"; exit 1; }

echo "Installateur"
out=$(mktemp); trap 'rm -f "$out"' EXIT
bash pi/build.sh "$out"
list=$(sed '1,/^__ARCHIVE__$/d' "$out" | base64 -d | tar -tz)
for file in portable/api.py portable/ecran-rp2040.py portable/web/index.html kvm/web/app.js iso/web/app.js cle/web/app.js portable/cle.py portable/maj.py portable/suivi.py portable/sauvegarde.py batterie/web/app.js portable/version.json wifi/web/app.js reglages/web/app.js; do
	grep -qx "./$file" <<< "$list" || { echo "Absent de l'installateur : $file"; exit 1; }
done

echo "Batterie"
python3 tests/suivi.py

echo "Documentation"
python3 tests/docs.py
echo "Tout est bon"
