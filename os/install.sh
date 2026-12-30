#!/bin/sh
# Set up MultiKVM on a minimal Debian 13 install. Safe to run again to update.
# Run from a copy of the project:  sudo sh os/install.sh
set -eu
# Plain "su" keeps the user's PATH, which lacks useradd and other admin tools.
PATH="$PATH:/usr/local/sbin:/usr/sbin:/sbin"

[ "$(id -u)" = 0 ] || { echo "Run as root: use sudo, or 'su -' first." >&2; exit 1; }
src=$(cd "$(dirname "$0")/.." && pwd)

apt-get update
apt-get install -y --no-install-recommends \
    ustreamer python3 python3-aiohttp python3-serial python3-pil openssl v4l-utils git ca-certificates openssh-client

# H.264 with Intel Quick Sync. Optional: without it the page stays on MJPEG.
# The non-free driver can encode on more processors, if that component is enabled.
apt-get install -y --no-install-recommends ffmpeg ||
    echo "ffmpeg could not be installed; H.264 will not work."
apt-get install -y --no-install-recommends intel-media-va-driver-non-free ||
    apt-get install -y --no-install-recommends intel-media-va-driver ||
    echo "No Intel video driver was installed; H.264 will not work."
getent group render >/dev/null || groupadd --system render

id multikvm >/dev/null 2>&1 ||
    useradd --system --no-create-home --shell /usr/sbin/nologin multikvm

install -d /opt/multikvm /opt/multikvm/web
install -m 644 "$src"/server/*.py "$src/tools/kvmproto.py" /opt/multikvm/
install -m 644 "$src"/server/web/* /opt/multikvm/web/
install -m 755 "$src/os/multikvm-devices" /usr/local/bin/
install -m 755 "$src/os/multikvm-update" "$src/os/multikvm-power" /usr/local/sbin/
install -m 644 "$src"/os/multikvm.service "$src"/os/multikvm-update.service \
    "$src"/os/multikvm-update.path "$src"/os/multikvm-power.service \
    "$src"/os/multikvm-power.path /etc/systemd/system/
# Which commit is installed, for the web page and the updater. The number of
# commits is the version number, so it goes up with every change.
repo() { git -c safe.directory="$src" -C "$src" "$@" 2>/dev/null; }
if head=$(repo log -1 --format='%H %cs'); then
    echo "$head $(repo rev-list --count HEAD)"
else
    echo "local-copy"
fi > /opt/multikvm/version
# What changed, newest first, for the same page. Empty without Git.
repo log -100 --format='%h %cs %s' > /opt/multikvm/changelog || true

install -d -m 750 -g multikvm /etc/multikvm
[ -f /etc/multikvm/config.toml ] ||
    install -m 640 -g multikvm "$src/os/config.example.toml" /etc/multikvm/config.toml

[ -f /etc/multikvm/update.conf ] ||
    install -m 640 -g multikvm "$src/os/update.conf.example" /etc/multikvm/update.conf

if [ ! -f /etc/multikvm/key.pem ]; then
    openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes \
        -days 825 -subj "/CN=$(hostname)" \
        -addext "subjectAltName=DNS:$(hostname),DNS:$(hostname).local" \
        -keyout /etc/multikvm/key.pem -out /etc/multikvm/cert.pem
    chgrp multikvm /etc/multikvm/key.pem /etc/multikvm/cert.pem
    chmod 640 /etc/multikvm/key.pem /etc/multikvm/cert.pem
fi

if [ ! -f /etc/multikvm/password ]; then
    echo "Choose the web login password."
    python3 /opt/multikvm/kvmd.py --set-password
    chgrp multikvm /etc/multikvm/password
    chmod 640 /etc/multikvm/password
fi

systemctl daemon-reload
systemctl enable multikvm
systemctl enable --now multikvm-update.path
rm -f /var/lib/multikvm/power-request  # never act on an old one
systemctl enable --now multikvm-power.path
systemctl restart multikvm
port=$(sed -n 's/^port *= *\([0-9]*\).*/\1/p' /etc/multikvm/config.toml)
echo "Running: https://$(hostname -I | cut -d' ' -f1):${port:-443}"
echo "Add your computers on the Settings page."
