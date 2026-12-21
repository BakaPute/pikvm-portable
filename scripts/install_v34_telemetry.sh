#!/usr/bin/env bash
# Install an optional V3.4 telemetry exporter. The original source stays intact.
set -Eeuo pipefail
umask 077
cd -- "$(dirname -- "$0")/.."
service=pikvm-bouton34.service
wrapper=/usr/local/lib/portable-readonly/scripts/publish_v34_status.py
dropin=/etc/systemd/system/"$service".d/portable-telemetry.conf
backup_root=/root/portable-readonly-backups
case "${1:---simulate}" in
    --simulate) printf '%s\n' "$wrapper" "$dropin"; exit 0 ;;
    --install|--rollback) action=$1 ;;
    *) exit 2 ;;
esac
[[ $EUID = 0 ]]
exec 9>/run/pikvm-portable-readonly.install.lock
flock -n 9
for unit in sshd kvmd kvmd-nginx "$service"; do systemctl is-active --quiet "$unit"; done
for mount in / /boot; do findmnt -no OPTIONS "$mount" | grep -qw ro; done
echo '8e37b5e80ccf5849a246574329c2e596cc02268f0a74441260c801bb95fe059b  /root/PiKVM_V3_4.py' | sha256sum --status -c
[[ $(systemctl show "$service" -p FragmentPath --value) == /etc/systemd/system/"$service" ]]

restore() {
    (cd -- "$1"; sha256sum --status -c SHA256SUMS) || return
    rw || return
    rm -f -- "$wrapper" "$dropin" || return
    tar -xf "$1/files.tar" -C / || return
    sync
    ro || return
    systemctl daemon-reload && systemctl restart "$service"
}

undo=""
finish() {
    rc=$?
    trap - EXIT
    set +e
    if (( rc != 0 )) && [[ -n $undo ]]; then
        restore "$undo" || echo "Rollback failed: $undo" >&2
    fi
    sync
    ro || rc=1
    exit "$rc"
}

if [[ $action == --rollback ]]; then
    [[ ${2:-} =~ ^telemetry-[0-9]{8}T[0-9]{6}-[A-Za-z0-9]+$ ]]
    trap finish EXIT
    restore "$backup_root/$2"
    exit 0
fi

for target in "$wrapper" "$dropin"; do [[ $(realpath -m "$target") == "$target" ]]; done
trap finish EXIT
rw
install -d -m 0700 "$backup_root"
backup=$(mktemp -d "$backup_root/telemetry-$(date -u +%Y%m%dT%H%M%S)-XXXXXXXX")
existing=()
for target in "$wrapper" "$dropin"; do
    if [[ -f $target ]]; then existing+=("${target#/}"); fi
done
tar -cf "$backup/files.tar" -C / --files-from /dev/null "${existing[@]}"
tar -df "$backup/files.tar" -C /
(cd -- "$backup"; sha256sum files.tar > SHA256SUMS; sha256sum --status -c SHA256SUMS)
undo=$backup
echo "Sauvegarde $backup"
install -D -m 0644 scripts/publish_v34_status.py "$wrapper"
install -D -m 0644 systemd/"$service".d/portable-telemetry.conf "$dropin"
cmp scripts/publish_v34_status.py "$wrapper"
cmp systemd/"$service".d/portable-telemetry.conf "$dropin"
sync
ro
systemd-analyze verify "$service"
systemctl daemon-reload
systemctl restart "$service"
consecutive=0
for ((i=0; i<70; i++)); do
    if systemctl is-active --quiet "$service" &&
        python -c 'from pathlib import Path; import json,time; d=json.loads(Path("/run/pikvm-v34-status/status.json").read_bytes()); raise SystemExit(not (d.get("online") is True and 0 <= time.monotonic()-d["monotonic"] <= 2.5))' 2>/dev/null; then
        consecutive=$((consecutive + 1))
        if (( consecutive >= 5 )); then exit 0; fi
    else
        consecutive=0
    fi
    sleep .5
done
exit 1
