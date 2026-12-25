#!/bin/bash
# Interface Portable pour PiKVM.  bash portable-web.sh [installer|retirer]
# Ne redémarre ni le Pi, ni KVMD, ni le RP2040.
set -uo pipefail

EXTRAS=/usr/share/kvmd/extras
MODULES="portable kvm iso cle batterie wifi reglages"
UNIT=/etc/systemd/system/portable-api.service
API=/run/portable/api.sock
CSS=/etc/kvmd/web.css
CONF=/run/kvmd/nginx.conf
BEGIN='/* >>> portable-web */'
END='/* <<< portable-web */'
OLD=pikvm-bouton34  # Ancien service de l'écran, remplacé par portable-api
OLD_WAS=
SAVE=
MODE=

say() { echo "[portable] $*"; }
die() { say "ERREUR : $*"; exit 1; }

strip_theme() {
	awk -v b="$BEGIN" -v e="$END" '$0==b{s=1} !s{print} $0==e{s=0}' "$1"
}

check_nginx() {
	nginx -t -q -p /etc/kvmd/nginx -c "$CONF" \
		-g 'pid /tmp/portable-nginx-test.pid; user kvmd-nginx; error_log stderr;'
}

start_api() {
	systemctl daemon-reload
	if [ -f "$UNIT" ]; then systemctl enable -q portable-api && systemctl restart portable-api; fi
}

finish() {
	local code=$? m
	trap - EXIT HUP INT TERM
	if [ -n "$SAVE" ] && [ "$code" -ne 0 ]; then
		say "Échec : remise en place de l'état précédent"
		systemctl disable -q --now portable-api 2>/dev/null
		for m in $MODULES; do
			rm -rf "${EXTRAS:?}/${m:?}"
			[ -d "$SAVE/$m" ] && cp -a "$SAVE/$m" "$EXTRAS/$m"
		done
		rm -f "$UNIT"
		[ -f "$SAVE/unit" ] && cp -a "$SAVE/unit" "$UNIT"
		cp -a "$SAVE/web.css" "$CSS"
		[ -n "$OLD_WAS" ] && systemctl enable -q --now "$OLD"
		start_api
		check_nginx && systemctl reload kvmd-nginx
	fi
	rm -f /tmp/portable-nginx-test.pid
	[ -n "$SAVE" ] && rm -rf "${SAVE:?}"
	sync
	ro >/dev/null 2>&1 || say "ATTENTION : système resté en écriture, relance la commande ro"
	exec 9>&-
	[ "$code" -eq 0 ] && [ "$MODE" = installer ] && wait_wifi
	exit "$code"
}

# Le service prépare le Wi-Fi une fois la carte de nouveau en lecture seule.
wait_wifi() {
	local i state
	say "Préparation du Wi-Fi (la connexion peut se figer quelques secondes)..."
	for i in $(seq 1 40); do
		state=$(curl -s --max-time 10 --unix-socket "$API" http://portable/wifi)
		case "$state" in
			*'"problem": ""'*) say "OK : menu Wi-Fi prêt"; return ;;
			*'Préparation du Wi-Fi'*|"") sleep 2 ;;
			*) say "Le menu Wi-Fi n'est pas disponible : $state"; return ;;
		esac
	done
	say "Le Wi-Fi n'est pas encore prêt, regarde le menu Wi-Fi dans une minute"
}

ask() { curl -ks -o /dev/null -w "%{$2}" --max-time 10 "$1"; }

# L'ancien nginx peut répondre encore un instant : on attend la nouvelle redirection.
verify() {
	local base=https://127.0.0.1 i root
	[ "$(ask $base/login/ http_code)" = 000 ] && base=http://127.0.0.1
	for i in 1 2 3 4 5 6 7 8 9 10; do
		root=$(ask $base/ redirect_url)
		if [ "$(ask $base/login/ http_code)" = 200 ]; then
			case "$1:$root" in
				on:*/portable/) return 0 ;;
				off:*/portable/) ;;
				off:*) return 0 ;;
			esac
		fi
		sleep 1
	done
	return 1
}

main() {
	local mode=${1:-installer} tmp m
	case "$mode" in installer|retirer) ;; *) die "usage : bash portable-web.sh [installer|retirer]";; esac
	[ "$(id -u)" = 0 ] || die "à lancer en root"
	[ -d "$EXTRAS" ] && [ -f "$CSS" ] || die "installation PiKVM non reconnue"
	[ -f "$CONF" ] && grep -q 'extras/\*/nginx.ctx-server.conf' "$CONF" || die "configuration nginx non reconnue"
	systemctl is-active -q kvmd-nginx || die "kvmd-nginx n'est pas actif"
	grep -qs '^/dev/' /sys/kernel/config/usb_gadget/kvmd/functions/mass_storage.usb0/lun.0/file \
		&& die "le mode clé USB est actif, termine-le d'abord dans le menu ISO"
	check_nginx || die "nginx signale déjà une erreur, rien n'a été modifié"

	mkdir -p /run/portable && exec 9>/run/portable/rw.lock && flock -w 60 9 || die "une autre écriture est en cours"
	MODE=$mode
	trap finish EXIT
	trap 'exit 1' HUP INT TERM
	rw >/dev/null 2>&1 || die "passage en écriture impossible"
	tmp=$(mktemp -d /tmp/portable.XXXXXX) || die "dossier temporaire"
	for m in $MODULES; do
		[ -d "$EXTRAS/$m" ] && { cp -a "$EXTRAS/$m" "$tmp/$m" || die "sauvegarde"; }
	done
	[ -f "$UNIT" ] && { cp -a "$UNIT" "$tmp/unit" || die "sauvegarde"; }
	cp -a "$CSS" "$tmp/web.css" || die "sauvegarde"
	strip_theme "$CSS" > "$tmp/new.css" || die "lecture du thème"
	if [ "$mode" = installer ]; then
		mkdir "$tmp/new" || die "dossier temporaire"
		sed '1,/^__ARCHIVE__$/d' "$SELF" | base64 -d | tar -xzf - -C "$tmp/new" --no-same-owner || die "archive illisible"
		cp "$SELF" "$tmp/new/portable/portable-web.sh" || die "copie"
		{ echo "$BEGIN"; cat "$tmp/new/portable/theme.css"; echo "$END"; } >> "$tmp/new.css" || die "thème"
		find "$tmp/new" -exec touch {} + || die "dates"  # Le navigateur reconnaît ainsi les nouveaux fichiers
		python3 -m compileall -q "$tmp/new/portable" >/dev/null 2>&1  # Démarrage plus rapide
		chown -R root:root "$tmp/new" && chmod -R u=rwX,go=rX "$tmp/new" || die "droits"
	fi
	SAVE=$tmp
	if [ "$mode" = installer ] && systemctl is-enabled -q "$OLD" 2>/dev/null; then
		OLD_WAS=1
		systemctl disable -q --now "$OLD" || die "arrêt de l'ancien service de l'écran"
	fi

	for m in $MODULES; do rm -rf "${EXTRAS:?}/${m:?}"; done
	if [ "$mode" = installer ]; then
		for m in $MODULES; do cp -a "$tmp/new/$m" "$EXTRAS/$m" || die "copie"; done
		cp "$EXTRAS/portable/portable-api.service" "$UNIT" || die "service"
	else
		systemctl disable -q --now portable-api 2>/dev/null
		rm -f "$UNIT" /etc/kvmd/override.d/0101-portable-cle.yaml
		[ -f "/etc/systemd/system/$OLD.service" ] && systemctl enable -q --now "$OLD"
	fi
	cat "$tmp/new.css" > "$CSS" || die "écriture du thème"

	start_api || die "le service Portable ne démarre pas"
	check_nginx || die "configuration refusée par nginx"
	systemctl reload kvmd-nginx || die "rechargement de nginx"
	if [ "$mode" = installer ]; then
		verify on || die "la nouvelle page ne répond pas"
		[ "$(curl -s -o /dev/null -w '%{http_code}' --retry 10 --retry-delay 1 --retry-all-errors --max-time 15 --unix-socket "$API" http://portable/modules)" = 200 ] \
			|| die "le service Portable ne répond pas"
		say "OK : interface installée. Ouvre https://<adresse-du-Pi>/"
	else
		verify off || die "PiKVM ne répond pas"
		say "OK : interface d'origine rétablie. Les réseaux Wi-Fi enregistrés sont conservés."
	fi
}

# Travaille toujours depuis /tmp : un script ouvert sur la carte bloquerait « ro ».
SELF=$(readlink -f "$0")
case "$SELF" in
	/tmp/*) cd / && main "$@"; exit $? ;;
	*) cp "$SELF" /tmp/portable-web-run.sh && exec bash /tmp/portable-web-run.sh "$@" ;;
esac
__ARCHIVE__
