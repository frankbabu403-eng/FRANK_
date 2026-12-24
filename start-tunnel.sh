#!/bin/bash
# Free Cloudflare quick tunnel for FRANK Mini App (no account/card/ID).
# URL badle to .env me MINI_APP_URL update karke bot restart kar deta hai.
cd ~/FRANK_ || exit 1
mkdir -p data
while true; do
  : > data/tunnel.log
  ./bin/cloudflared tunnel --no-autoupdate --url http://127.0.0.1:10000 >> data/tunnel.log 2>&1 &
  CF=$!
  URL=""
  for i in $(seq 1 60); do
    URL=$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' data/tunnel.log | head -1)
    [ -n "$URL" ] && break
    kill -0 $CF 2>/dev/null || break
    sleep 2
  done
  if [ -n "$URL" ]; then
    echo "$URL" > data/miniapp-url.txt
    CUR=$(grep '^MINI_APP_URL=' .env 2>/dev/null | head -1 | cut -d= -f2-)
    if [ "$CUR" != "$URL" ]; then
      grep -v '^MINI_APP_URL=' .env > .env.tmp
      echo "MINI_APP_URL=$URL" >> .env.tmp
      chmod 600 .env.tmp
      mv .env.tmp .env
      tmux kill-session -t frank 2>/dev/null
      sleep 2
      tmux new-session -d -s frank -c ~/FRANK_ ./start-bot.sh
    fi
  fi
  wait $CF
  sleep 10
done
