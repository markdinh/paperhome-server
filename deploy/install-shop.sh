#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
getent passwd paperhome-shop >/dev/null || useradd --system --user-group --no-create-home --home-dir /var/lib/paperhome-shop --shell /usr/sbin/nologin paperhome-shop
install -d -m 2750 -o paperhome -g paperhome-shop /var/lib/paperhome-access
touch /var/lib/paperhome-access/changed
chown paperhome-shop:paperhome-shop /var/lib/paperhome-access/changed
chmod 600 /var/lib/paperhome-access/changed
install -d -m 755 /opt/paperhome-shop
install -m 644 shopping/{index.html,list.css,list.js,list_app.py,requirements.txt,manifest.webmanifest,icon-*.png} /opt/paperhome-shop/
install -m 644 shopping/public.example.json /opt/paperhome-shop/
if test -f shopping/public.local.json; then
    install -m 640 -g paperhome-shop shopping/public.local.json /opt/paperhome-shop/
fi
python3 -m venv /opt/paperhome-shop/venv
/opt/paperhome-shop/venv/bin/python -m pip install --disable-pip-version-check -q -r shopping/requirements.txt
/opt/paperhome/venv/bin/python -m pip install --disable-pip-version-check -q --no-deps qrcode==8.2
install -m 644 deploy/paperhome-{shop,guest-refresh}.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now paperhome-shop paperhome-guest-refresh
