#!/usr/bin/env bash
# Original ISO and Wi-Fi backend with the legacy power and I2C routes excluded.
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "$0")/.."
lib=/usr/local/lib/portable-original
extra=/usr/share/kvmd/extras/portable-soldered-tools
unit=/etc/systemd/system/portable-soldered-tools.service
folders=/usr/local/bin/pikvm-image-folders
service=${unit##*/}
files=("$unit" "$folders" "$lib/wifi-wizard-api"
       "$extra/nginx.ctx-server.conf" "$extra/nginx.ctx-http.conf")
check=(nginx -t -p /etc/kvmd/nginx -c /run/kvmd/nginx.conf
       -g 'pid /run/kvmd/nginx.pid; user kvmd-nginx; error_log stderr;')
[[ $EUID = 0 && -f $lib/installation ]]
exec 9>/run/pikvm-portable-original.install.lock
flock -n 9

remove_tools() {
    systemctl disable --now "$service" 2>/dev/null || :
    rm -f -- "${files[@]}" || return
    systemctl daemon-reload && "${check[@]}" && systemctl reload kvmd-nginx
}
undo=no
finish() {
    rc=$?
    trap - EXIT
    set +e
    if (( rc != 0 )) && [[ $undo == yes ]]; then remove_tools || rc=1; fi
    sync
    ro || rc=1
    exit "$rc"
}
if [[ ${1:-} == --rollback ]]; then
    trap finish EXIT
    rw
    remove_tools
    exit
fi
[[ ${1:-} == --install ]]
for path in "${files[@]}"; do
    [[ $(realpath -m "$path") == "$path" && ! -e $path && ! -L $path ]]
done
"${check[@]}"
trap finish EXIT
rw
backup=$(mktemp -d /root/portable-original-backups/tools-XXXXXXXX)
tar -cf "$backup/config.tar" -C / etc/kvmd/nginx etc/wpa_supplicant
tar -df "$backup/config.tar" -C /
(cd -- "$backup"; sha256sum config.tar > SHA256SUMS; sha256sum --status -c SHA256SUMS)
echo "Sauvegarde $backup"
undo=yes
install -m 0644 scripts/wifi-wizard-api "$lib/"
install -D -m 0755 scripts/pikvm-image-folders "$folders"
install -D -m 0644 kvmd-extras/portable-os/nginx.soldered-tools.conf "$extra/nginx.ctx-server.conf"
echo 'upstream portable_tools { server 127.0.0.1:9876; }' >"$extra/nginx.ctx-http.conf"
sed 's@^ExecStart=.*@ExecStart=/usr/bin/python -B /usr/local/lib/portable-original/wifi-wizard-api@' \
    systemd/wifi-wizard-api.service >"$unit"
sed -i '/^\[Service\]$/a Environment=PYTHONPATH=/usr/local/lib/portable-original' "$unit"
chmod 0644 "$unit" "$extra/nginx.ctx-http.conf"
"${check[@]}"
systemctl daemon-reload
systemctl start "$service"
systemctl reload kvmd-nginx
for ((i=0; i<30; i++)); do
    code=$(curl -ksS -o /dev/null -w '%{http_code}' https://127.0.0.1/extras/wifi-wizard/api/status) || :
    [[ $code == 401 ]] && break
    sleep .25
done
[[ $code == 401 ]]
[[ $(curl -ksS -o /dev/null -w '%{http_code}' https://127.0.0.1/extras/wifi-wizard/api/pikvm-poweroff) == 404 ]]
systemctl is-active --quiet "$service"
systemctl enable "$service"
