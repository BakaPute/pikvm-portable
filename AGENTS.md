# Consignes pour les assistants de développement

Lire d'abord [docs/fr/4-fonctionnement.md](docs/fr/4-fonctionnement.md) et [docs/fr/7-historique.md](docs/fr/7-historique.md).

## Sécurité du matériel

- GP2 doit être haut dès la première instruction de `rp2040/main.py`. Il ne passe à 0 qu'après un armement valide, la séquence complète sur GP11 et le bouton relâché, ou après une confirmation à l'écran quand le Pi ne répond plus.
- Une erreur, une perte de liaison ou un délai ne coupe jamais l'alimentation. Pas de watchdog.
- Ne jamais demander de réinitialiser ou de reprogrammer le RP2040 par USB tant que le Pi en dépend.
- L'application du RP2040 reste sous 32768 octets et garde les commandes `ARM32`, `CANCEL32`, `BEGIN32`, `DATA32`, `END32`.
- Un seul programme ouvre `/dev/ttyAMA0` : `portable-api`.
- Le stockage des images n'est jamais monté par le Pi et prêté au PC en même temps. La clé USB virtuelle branchée au PC n'est jamais montée en écriture par le Pi.

- Tout nouveau message du RP2040 utilise une lettre nouvelle : une version plus ancienne du service doit pouvoir l'ignorer. Ne jamais ajouter de champ à un message existant.
- Le chargeur `rp2040/main.py` parle encore l'ancien protocole `PING3X`. C'est le secours si l'application plante : garder `watch_legacy` dans `pi/ecran.py`.

## Travail

- Avant de publier : `bash tests/verifier.sh`. Après un changement dans `rp2040/` : `python3 rp2040/faire_uf2.py`, puis `python3 tests/emulateur/essai.py`.
- Tout nouveau module déclare ses réglages dans son `manifest.yaml`.
- La documentation existe en français et en anglais. Modifier les deux.
- Distinguer ce qui est testé sur banc de ce qui l'est sur le vrai appareil, et tenir à jour le tableau de validation des deux README.
- Aucun mot de passe, jeton, adresse privée, nom de réseau réel ni journal brut dans le dépôt. Retirer les métadonnées des photos.
- Pas de réécriture de l'historique de `main` ni de `archive/avant-refonte`.
