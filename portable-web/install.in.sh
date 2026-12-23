#!/bin/bash
# Interface Portable pour PiKVM.  bash portable-web.sh [installer|retirer]
# Ne redémarre ni le Pi, ni KVMD, ni le RP2040 : nginx recharge sa configuration.
set -uo pipefail

EXTRAS=/usr/share/kvmd/extras
DEST=$EXTRAS/portable
CSS=/etc/kvmd/web.css
CONF=/run/kvmd/nginx.conf
BEGIN='/* >>> portable-web */'
END='/* <<< portable-web */'
SAVE=

say() { echo "[portable] $*"; }
die() { say "ERREUR : $*"; exit 1; }

strip_theme() {
	awk -v b="$BEGIN" -v e="$END" '$0==b{s=1} !s{print} $0==e{s=0}' "$1"
}

check_nginx() {
	nginx -t -q -p /etc/kvmd/nginx -c "$CONF" \
		-g 'pid /tmp/portable-nginx-test.pid; user kvmd-nginx; error_log stderr;'
}

finish() {
	local code=$?
	trap - EXIT HUP INT TERM
	if [ -n "$SAVE" ] && [ "$code" -ne 0 ]; then
		say "Échec : remise en place de l'état précédent"
		rm -rf "$DEST"
		[ -d "$SAVE/portable" ] && cp -a "$SAVE/portable" "$DEST"
		cp -a "$SAVE/web.css" "$CSS"
		check_nginx && systemctl reload kvmd-nginx
	fi
	rm -f /tmp/portable-nginx-test.pid
	[ -n "$SAVE" ] && rm -rf "$SAVE"
	sync
	ro >/dev/null 2>&1 || say "ATTENTION : système resté en écriture, relance la commande ro"
	exit "$code"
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
	local mode=${1:-installer} tmp
	case "$mode" in installer|retirer) ;; *) die "usage : bash portable-web.sh [installer|retirer]";; esac
	[ "$(id -u)" = 0 ] || die "à lancer en root"
	[ -d "$EXTRAS" ] && [ -f "$CSS" ] || die "installation PiKVM non reconnue"
	[ -f "$CONF" ] && grep -q 'extras/\*/nginx.ctx-server.conf' "$CONF" || die "configuration nginx non reconnue"
	systemctl is-active -q kvmd-nginx || die "kvmd-nginx n'est pas actif"
	check_nginx || die "nginx signale déjà une erreur, rien n'a été modifié"

	trap finish EXIT
	trap 'exit 1' HUP INT TERM
	rw >/dev/null 2>&1 || die "passage en écriture impossible"
	tmp=$(mktemp -d /tmp/portable.XXXXXX) || die "dossier temporaire"
	[ -d "$DEST" ] && { cp -a "$DEST" "$tmp/portable" || die "sauvegarde"; }
	cp -a "$CSS" "$tmp/web.css" || die "sauvegarde"
	SAVE=$tmp

	strip_theme "$CSS" > "$tmp/new.css" || die "lecture du thème"
	rm -rf "$DEST"
	if [ "$mode" = installer ]; then
		mkdir -p "$DEST" || die "création du dossier"
		sed '1,/^__ARCHIVE__$/d' "$SELF" | base64 -d | tar -xzf - -C "$DEST" --no-same-owner || die "archive illisible"
		cp "$SELF" "$DEST/portable-web.sh" || die "copie"
		{ echo "$BEGIN"; cat "$DEST/theme.css"; echo "$END"; } >> "$tmp/new.css" || die "thème"
		chown -R root:root "$DEST" && chmod -R u=rwX,go=rX "$DEST" || die "droits"
	fi
	cat "$tmp/new.css" > "$CSS" || die "écriture du thème"

	check_nginx || die "configuration refusée par nginx"
	systemctl reload kvmd-nginx || die "rechargement de nginx"
	if [ "$mode" = installer ]; then
		verify on || die "la nouvelle page ne répond pas"
		say "OK : interface installée. Ouvre https://<adresse-du-Pi>/"
	else
		verify off || die "PiKVM ne répond pas"
		say "OK : interface d'origine rétablie"
	fi
}

# Travaille toujours depuis /tmp : un script ouvert sur la carte bloquerait « ro ».
SELF=$(readlink -f "$0")
case "$SELF" in
	/tmp/*) cd / && main "$@"; exit $? ;;
	*) cp "$SELF" /tmp/portable-web-run.sh && exec bash /tmp/portable-web-run.sh "$@" ;;
esac
__ARCHIVE__
