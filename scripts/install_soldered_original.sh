#!/usr/bin/env bash
# Install the original Web application and API without legacy hardware units.
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "$0")/.."
web=/usr/share/kvmd/web
app="$web/extras/portable-os"
route="$web/legacy/routes.js"
extra=/usr/share/kvmd/extras/portable-os
lib=/usr/local/lib/portable-original
unit=/etc/systemd/system/pikvm-portable-original.service
service=pikvm-portable-original.service
backups=/root/portable-original-backups
paths=("$app" "$route" "$extra" "$lib" "$unit")
check=(nginx -t -p /etc/kvmd/nginx -c /run/kvmd/nginx.conf
       -g 'pid /run/kvmd/nginx.pid; user kvmd-nginx; error_log stderr;')
[[ $EUID = 0 ]]
exec 9>/run/pikvm-portable-original.install.lock
flock -n 9

remove_installation() {
    systemctl disable --now "$service" 2>/dev/null || :
    rm -rf -- "$app" "$extra" "$lib" || return
    rm -f -- "$route" "$unit" || return
    systemctl daemon-reload && "${check[@]}" && systemctl reload kvmd-nginx
}
restore_backup() {
    (cd -- "$backup" && sha256sum --status -c SHA256SUMS) || return
    remove_installation
}
undo=no
finish() {
    rc=$?
    trap - EXIT
    set +e
    if (( rc != 0 )) && [[ $undo == yes ]]; then
        restore_backup || echo "Rollback failed: $backup" >&2
    fi
    sync
    ro || rc=1
    exit "$rc"
}

if [[ ${1:-} == --rollback ]]; then
    [[ ${2:-} =~ ^[0-9]{8}T[0-9]{6}-[A-Za-z0-9]+$ ]]
    backup="$backups/$2"
    [[ -f "$lib/installation" && $(cat "$lib/installation") == "$2" ]]
    [[ ! -e /etc/systemd/system/portable-soldered-tools.service ]]
    trap finish EXIT
    rw
    restore_backup
    exit
fi

[[ ${1:-} == --install ]]
for path in "${paths[@]}"; do
    [[ $(realpath -m "$path") == "$path" && ! -e $path && ! -L $path ]]
done
for current in sshd kvmd kvmd-nginx pikvm-bouton34 pikvm-portable-readonly; do
    systemctl is-active --quiet "$current"
done
findmnt -no OPTIONS / | grep -qw ro
"${check[@]}"
trap finish EXIT
rw
install -d -m 0700 "$backups"
backup=$(mktemp -d "$backups/$(date -u +%Y%m%dT%H%M%S)-XXXXXXXX")
tar -cf "$backup/files.tar" -C / etc/kvmd/nginx usr/share/kvmd/web/index.html
tar -df "$backup/files.tar" -C /
(cd -- "$backup"; sha256sum files.tar > SHA256SUMS; sha256sum --status -c SHA256SUMS)
undo=yes
echo "Sauvegarde $backup"

install -d -m 0755 "$app" "$extra" "$lib"
printf '%s\n' "${backup##*/}" >"$lib/installation"
cp -r web/extras/portable-os/. "$app/"
find "$app" -type d -exec chmod 0755 {} +
find "$app" -type f -exec chmod 0644 {} +
install -D -m 0644 web/legacy/routes.js "$route"
install -m 0644 kvmd-extras/portable-os/nginx.soldered.conf "$extra/nginx.ctx-server.conf"
install -m 0644 kvmd-extras/portable-os/nginx.ctx-http.conf "$extra/"
install -m 0644 scripts/pikvm-portable-api scripts/pikvm-share-api "$lib/"
for name in config activity settings oled oled_ui oled_nav oled_control gestures iso transfer rp2040 security security_bridge security_admin access ssh; do
    install -m 0644 "scripts/pikvm_$name.py" "$lib/"
done
sed 's@^ExecStart=.*@ExecStart=/usr/bin/python -B /usr/local/lib/portable-original/pikvm-portable-api@' \
    systemd/pikvm-portable-api.service >"$unit"
chmod 0644 "$unit"
"${check[@]}"
systemctl daemon-reload
systemctl start "$service"
for ((i=0; i<30; i++)); do
    code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:9878/extras/portable-os/api/status) || :
    [[ $code == 401 ]] && break
    sleep .25
done
[[ $code == 401 ]]
systemctl reload kvmd-nginx
for ((i=0; i<20; i++)); do
    redirect=$(curl -ksS -o /dev/null -w '%{redirect_url}' https://127.0.0.1/)
    [[ $redirect == */extras/portable-os/ ]] && break
    sleep .25
done
[[ $redirect == */extras/portable-os/ ]]
[[ $(curl -ksS -o /dev/null -w '%{http_code}' https://127.0.0.1/login/) == 200 ]]
[[ $(curl -ksS -o /dev/null -w '%{http_code}' https://127.0.0.1/legacy/) == 302 ]]
[[ $(curl -ksS -o /dev/null -w '%{http_code}' https://127.0.0.1/extras/portable-os/api/status) == 401 ]]
for current in sshd kvmd kvmd-nginx pikvm-bouton34 "$service"; do systemctl is-active --quiet "$current"; done
systemctl enable "$service"
