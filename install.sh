#!/bin/bash
# VPS (Ubuntu/Debian) one-command install:  sudo bash install.sh
set -e
[ "$(id -u)" = 0 ] || { echo "sudo bash install.sh चलाएँ"; exit 1; }
SRC="$(cd "$(dirname "$0")" && pwd)"; APP=/opt/frank-hosting; DATA=/var/lib/frank-hosting
apt-get update
apt-get install -y python3 python3-venv python3-dev gcc ffmpeg git curl
python3 -c 'import sys; sys.exit(sys.version_info < (3,10))' || { echo "Python 3.10+ चाहिए"; exit 1; }

# stop the old tmux setup, otherwise two bots fight over one token
systemctl stop frank-hosting 2>/dev/null || true
for s in frank frank-tunnel frank-runner; do tmux kill-session -t $s 2>/dev/null || true; done
(crontab -l 2>/dev/null | grep -v watchdog.sh) | crontab - || true

umask 022
mkdir -p $APP $DATA
cp -a "$SRC/." $APP/
chmod -R a+rX $APP
[ -f $APP/.env ] || { [ -f "$HOME/FRANK_/.env" ] && cp "$HOME/FRANK_/.env" $APP/.env; } || true
[ -f $DATA/hosting.sqlite3 ] || { [ -d "$HOME/FRANK_/data" ] && cp -a "$HOME/FRANK_/data/." $DATA/; } || true
touch $APP/.env; chmod 600 $APP/.env
setkv() { sed -i "/^$1=/d" $APP/.env; printf '%s=%s\n' "$1" "$2" >> $APP/.env; }
has() { grep -q "^$1=." $APP/.env; }
has BOT_TOKEN || { read -rsp "BOT_TOKEN: " v; echo; setkv BOT_TOKEN "$v"; }
has OWNER_ID || { read -rp "आपकी Telegram ID (OWNER_ID): " v; setkv OWNER_ID "$v"; }
grep -q "^PUBLIC_HOSTING=" $APP/.env || setkv PUBLIC_HOSTING 0
setkv DATA_DIR $DATA
# old quick-tunnel URLs are dead after restart
sed -i '/^MINI_APP_URL=.*trycloudflare\.com/d' $APP/.env

python3 -m venv $APP/.venv
$APP/.venv/bin/pip install -r $APP/requirements.txt

if ! command -v cloudflared >/dev/null; then
  curl -fL "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-$(dpkg --print-architecture)" -o /usr/local/bin/cloudflared
  chmod 755 /usr/local/bin/cloudflared
fi

cat > /etc/systemd/system/frank-hosting.service <<UNIT
[Unit]
Description=Frank Hosting
After=network-online.target
Wants=network-online.target
[Service]
WorkingDirectory=$APP
ExecStart=$APP/.venv/bin/python service.py
Restart=always
RestartSec=10
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now frank-hosting
sleep 20
journalctl -u frank-hosting -n 25 --no-pager
