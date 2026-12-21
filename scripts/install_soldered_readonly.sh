#!/usr/bin/env bash
# Install only the read-only dashboard. Run from a reviewed repository checkout.
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "$0")/.."
service=pikvm-portable-readonly.service
lib=/usr/local/lib/portable-readonly
extra=/usr/share/kvmd/extras/portable-readonly
backup_root=/root/portable-readonly-backups
nginx_check=(/usr/sbin/nginx -t -p /etc/kvmd/nginx -c /run/kvmd/nginx.conf
             -g 'pid /run/kvmd/nginx.pid; user kvmd-nginx; error_log stderr;')
sources=(scripts/serve_soldered_readonly.py tests/readonly_preview.py scripts/pikvm-share-api
         web/extras/portable-os/core/ui.js web/extras/portable-os/style.css
         systemd/"$service" tests/fixtures/readonly-preview.nginx.conf
         kvmd-extras/portable-readonly/nginx.ctx-http.conf web/extras/portable-os/logo.svg)
targets=("$lib/${sources[0]}" "$lib/${sources[1]}" "$lib/${sources[2]}"
         "$lib/${sources[3]}" "$lib/${sources[4]}"
         /etc/systemd/system/"$service" "$extra/nginx.ctx-server.conf" "$extra/nginx.ctx-http.conf"
         "$lib/${sources[8]}")

case "${1:---simulate}" in
    --simulate) printf '%s\n' "${targets[@]}"; exit 0 ;;
    --install|--rollback) action=$1 ;;
    *) exit 2 ;;
esac
[[ $EUID = 0 ]]
exec 9>/run/pikvm-portable-readonly.install.lock
flock -n 9
for unit in sshd kvmd kvmd-nginx pikvm-bouton34; do systemctl is-active --quiet "$unit"; done
for mount in / /boot; do findmnt -no OPTIONS "$mount" | grep -qw ro; done

check_backup() {
    (cd -- "$1"; sha256sum --status -c SHA256SUMS; tar -tf files.tar >/dev/null)
}

restore_files() {
    check_backup "$1"
    systemctl disable --now "$service" 2>/dev/null || true
    rm -f -- "${targets[@]}"
    tar -xf "$1/files.tar" -C /
    systemctl daemon-reload
    "${nginx_check[@]}"
    systemctl reload kvmd-nginx
    if [[ $(cat "$1/enabled") == yes ]]; then systemctl enable "$service"; fi
    if [[ $(cat "$1/active") == yes ]]; then systemctl start "$service"; fi
}

undo=""
finish() {
    rc=$?
    trap - EXIT
    set +e
    if (( rc != 0 )) && [[ -n $undo ]]; then
        (set -e; restore_files "$undo") || echo "Rollback failed: $undo" >&2
    fi
    sync
    ro || rc=1
    for mount in / /boot; do findmnt -no OPTIONS "$mount" | grep -qw ro || rc=1; done
    exit "$rc"
}

if [[ $action == --rollback ]]; then
    [[ ${2:-} =~ ^[0-9]{8}T[0-9]{6}-[A-Za-z0-9]+$ ]]
    rollback="$backup_root/$2"
    check_backup "$rollback"
    trap finish EXIT
    rw
    restore_files "$rollback"
    exit 0
fi

for source in "${sources[@]}"; do [[ -f $source && ! -L $source ]]; done
for target in "${targets[@]}"; do
    [[ $(realpath -m "$target") == "$target" ]]
    [[ ! -e $target || -f $target ]]
done
"${nginx_check[@]}"
trap finish EXIT
rw
install -d -m 0700 "$backup_root"
backup=$(mktemp -d "$backup_root/$(date -u +%Y%m%dT%H%M%S)-XXXXXXXX")
existing=()
for target in "${targets[@]}"; do
    if [[ -f $target ]]; then existing+=("${target#/}"); fi
done
tar -cf "$backup/files.tar" -C / --files-from /dev/null "${existing[@]}"
tar -df "$backup/files.tar" -C /
if systemctl is-enabled --quiet "$service"; then echo yes; else echo no; fi >"$backup/enabled"
if systemctl is-active --quiet "$service"; then echo yes; else echo no; fi >"$backup/active"
(cd -- "$backup"; sha256sum files.tar enabled active > SHA256SUMS)
check_backup "$backup"
undo=$backup
echo "Sauvegarde $backup"

for i in "${!sources[@]}"; do
    install -D -m 0644 -- "${sources[i]}" "${targets[i]}"
    cmp -- "${sources[i]}" "${targets[i]}"
done
"${nginx_check[@]}"
systemctl daemon-reload
systemctl restart "$service"
for ((i=0; i<20; i++)); do
    code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8769/api/status) || :
    [[ $code == 401 ]] && break
    sleep .25
done
[[ $code == 401 ]]
systemctl reload kvmd-nginx
url=https://127.0.0.1/extras/portable-readonly/api/status
for ((i=0; i<20; i++)); do
    code=$(curl -ksS -o /dev/null -w '%{http_code}' "$url") || :
    [[ $code == 401 ]] && break
    sleep .25
done
native=$(curl -ksS -o /dev/null -w '%{http_code}' https://127.0.0.1/login/)
invalid=$(curl -ksS -o /dev/null -w '%{http_code}' -H 'Cookie: auth_token=synthetic-invalid-preview' "$url")
printf 'Native %s, anonymous %s, invalid session %s\n' "$native" "$code" "$invalid"
[[ $native == 200 && $code == 401 && $invalid == 401 ]]
for unit in sshd kvmd kvmd-nginx pikvm-bouton34 "$service"; do systemctl is-active --quiet "$unit"; done
systemctl enable "$service"
