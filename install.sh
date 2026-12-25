#!/bin/bash
# PiKVM Portable : installe tout sur un PiKVM neuf (Raspberry Pi Zero 2 W, image DIY V2 HDMI-CSI).
#   curl -fsSL https://raw.githubusercontent.com/BakaPute/pikvm-portable/main/install.sh | bash
# Relancer la même commande met à jour. Pour tout retirer :
#   curl -fsSL https://raw.githubusercontent.com/BakaPute/pikvm-portable/main/install.sh | bash -s retirer
set -uo pipefail

REPO=BakaPute/pikvm-portable
REF=${PORTABLE_REF:-main}
BOOT=${PORTABLE_BOOT:-/boot}
MODEL=${PORTABLE_MODEL:-/proc/device-tree/model}
OVERLAY='dtoverlay=gpio-poweroff,gpiopin=17,active_delay_ms=100,inactive_delay_ms=100,timeout_ms=10000'
BEGIN='# >>> pikvm-portable'
END='# <<< pikvm-portable'

say() { echo "[pikvm-portable] $*"; }
die() { say "ERREUR : $*"; exit 1; }

cleanup() {
	local code=$?
	trap - EXIT
	cd /
	ro >/dev/null 2>&1
	[ -n "${WORK:-}" ] && rm -rf "${WORK:?}"
	exit "$code"
}

# Écrit un fichier de démarrage sans jamais le laisser à moitié rempli.
replace() {
	cp "$1" "$2.new" && sync -f "$2.new" && cmp -s "$1" "$2.new" && mv "$2.new" "$2" && sync -f "$2"
}

# Libère le port série du Pi pour le RP2040 et active le signal de fin d'arrêt.
boot_files() {
	local config=$BOOT/config.txt line=$BOOT/cmdline.txt
	CHANGED=
	if ! grep -qxF "$OVERLAY" "$config" || ! grep -qx 'enable_uart=1' "$config" || ! grep -qx 'dtoverlay=disable-bt' "$config"; then
		[ -f "$config.avant-portable" ] || cp "$config" "$config.avant-portable" || die "sauvegarde de config.txt"
		{
			cat "$config"
			printf '\n%s\n[all]\n' "$BEGIN"
			grep -qx 'enable_uart=1' "$config" || echo 'enable_uart=1'
			grep -qx 'dtoverlay=disable-bt' "$config" || echo 'dtoverlay=disable-bt'
			grep -qxF "$OVERLAY" "$config" || echo "$OVERLAY"
			echo "$END"
		} > "$WORK/config.txt" || die "préparation de config.txt"
		replace "$WORK/config.txt" "$config" || die "écriture de config.txt"
		CHANGED=1
	fi
	if grep -qE 'console=(serial0|ttyAMA0|ttyS0)' "$line"; then
		[ -f "$line.avant-portable" ] || cp "$line" "$line.avant-portable" || die "sauvegarde de cmdline.txt"
		sed -E 's/console=(serial0|ttyAMA0|ttyS0)[^ ]*//g; s/  +/ /g; s/^ //; s/ $//' "$line" > "$WORK/cmdline.txt" || die "préparation de cmdline.txt"
		grep -q 'root=' "$WORK/cmdline.txt" || die "cmdline.txt non reconnu, rien n'a été changé dedans"
		replace "$WORK/cmdline.txt" "$line" || die "écriture de cmdline.txt"
		CHANGED=1
	fi
	systemctl mask --now serial-getty@ttyAMA0.service >/dev/null 2>&1 || die "arrêt de la console série"
}

boot_restore() {
	local config=$BOOT/config.txt line=$BOOT/cmdline.txt
	CHANGED=
	if grep -qxF "$BEGIN" "$config"; then
		awk -v b="$BEGIN" -v e="$END" '$0==b{s=1} !s{print} $0==e{s=0}' "$config" > "$WORK/config.txt" && replace "$WORK/config.txt" "$config" || die "écriture de config.txt"
		CHANGED=1
	fi
	if [ -f "$line.avant-portable" ]; then
		replace "$line.avant-portable" "$line" && rm "$line.avant-portable" || die "écriture de cmdline.txt"
		CHANGED=1
	fi
	systemctl unmask serial-getty@ttyAMA0.service >/dev/null 2>&1
}

main() {
	local mode=${1:-installer} here model i
	case "$mode" in installer|retirer) ;; *) die "usage : install.sh [installer|retirer]" ;; esac
	[ "$(id -u)" = 0 ] || die "à lancer en root (commande su - dans le terminal de PiKVM)"
	command -v rw >/dev/null && command -v ro >/dev/null && [ -d /usr/share/kvmd ] || die "ce n'est pas un PiKVM"
	model=$(tr -d '\0' < "$MODEL" 2>/dev/null)
	case "$model" in *"Zero 2"*) ;; *) die "prévu pour un Raspberry Pi Zero 2 W, trouvé : ${model:-inconnu}" ;; esac
	[ -f "$BOOT/config.txt" ] && [ -f "$BOOT/cmdline.txt" ] || die "fichiers de démarrage introuvables dans $BOOT"

	WORK=$(mktemp -d /tmp/pikvm-portable.XXXXXX) || die "dossier temporaire"
	trap cleanup EXIT
	trap 'exit 1' HUP INT TERM
	here=
	[ -f "${BASH_SOURCE[0]:-}" ] && here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
	if [ -z "$here" ] || [ ! -f "$here/pi/build.sh" ]; then
		say "Téléchargement depuis GitHub ($REF)..."
		curl -fsSL --retry 3 "https://codeload.github.com/$REPO/tar.gz/$REF" -o "$WORK/depot.tar.gz" || die "téléchargement impossible, vérifie la connexion du Pi"
		mkdir "$WORK/depot" && tar -xzf "$WORK/depot.tar.gz" -C "$WORK/depot" --strip-components=1 || die "archive illisible"
		here=$WORK/depot
		# GitHub note le numéro de version dans l'en-tête de l'archive.
		PORTABLE_COMMIT=$(gzip -dc "$WORK/depot.tar.gz" 2>/dev/null | head -c 1024 | tr -d '\0' | grep -aoE 'comment=[0-9a-f]{40}' | cut -d= -f2)
		PORTABLE_DATE=$(stat -c %Y "$here/install.sh")
		export PORTABLE_COMMIT PORTABLE_DATE
	fi
	bash "$here/pi/build.sh" "$WORK/portable-web.sh" || die "assemblage"

	bash "$WORK/portable-web.sh" "$mode" || die "l'interface n'a pas été installée, l'état précédent a été remis"
	rw >/dev/null 2>&1 || die "passage en écriture impossible"
	if [ "$mode" = installer ]; then boot_files; else boot_restore; fi
	sync
	ro >/dev/null 2>&1 || say "Le système repassera en lecture seule au redémarrage"

	if [ "$mode" = installer ]; then say "OK : tout est installé."; else say "OK : PiKVM est revenu à son interface d'origine."; fi
	if [ -n "$CHANGED" ]; then
		if [ -n "${PORTABLE_NO_REBOOT:-}" ]; then
			say "Redémarre le Pi pour terminer : reboot"
		else
			say "Le Pi redémarre dans 10 secondes pour terminer (Ctrl+C pour attendre)."
			for i in 1 2 3 4 5 6 7 8 9 10; do sleep 1; done
			reboot
		fi
	fi
}

main "$@"
