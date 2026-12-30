#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
install -d -m 755 /usr/local/lib/paperhome /var/log/paperhome
for file in dashboard tizen; do
    touch "/var/log/paperhome/$file.log"
    chmod 640 "/var/log/paperhome/$file.log"
done
panels=$(PYTHONPATH=../app /opt/paperhome/venv/bin/python -c 'from manual_refresh import DISPLAYS; print(*DISPLAYS)')
units=()
for ip in $panels; do
    log="/var/log/paperhome/tizen-diagnostics-$ip.log"
    touch "$log"
    chmod 640 "$log"
    chgrp paperhome "$log"
    units+=("paperhome-diagnostics@$ip.service")
done
for unit in paperhome paperhome-sync; do
    install -D -m 644 logging.conf "/etc/systemd/system/$unit.service.d/logging.conf"
done
install -m 644 paperhome-{tizen,diagnostics@}.service /etc/systemd/system/
install -m 644 diagnostics.py /usr/local/lib/paperhome/
install -m 644 paperhome.logrotate /etc/logrotate.d/paperhome
install -m 644 paperhome-layout-review /etc/cron.d/paperhome-layout-review
install -m 644 paperhome-reliability /etc/cron.d/paperhome-reliability
install -D -m 644 efficiency.conf /etc/systemd/system/paperhome-sync.service.d/efficiency.conf
for unit in paperhome paperhome-sync paperhome-guest-refresh; do
    install -D -m 644 hardening.conf "/etc/systemd/system/$unit.service.d/hardening.conf"
done
systemctl daemon-reload
systemd-analyze verify paperhome-tizen.service "${units[@]}" paperhome.service paperhome-sync.service
systemctl enable paperhome-tizen.service "${units[@]}"
if systemctl is-enabled --quiet paperhome-diagnostics.service; then
    systemctl disable --now paperhome-diagnostics.service
fi
systemctl restart "${units[@]}"
