#!/bin/bash
cd ~/FRANK_
read -s -p "Bot token paste karo (dikhega nahi), phir Enter: " T; echo
[ -z "$T" ] && { echo "Token khali hai, kuch nahi badla"; exit 1; }
.venv/bin/python - "$T" <<PY
import sys, pathlib
p = pathlib.Path(".env"); lines = p.read_text().splitlines()
lines = [("BOT_TOKEN=" + sys.argv[1]) if l.startswith("BOT_TOKEN=") else l for l in lines]
p.write_text("\n".join(lines) + "\n")
PY
chmod 600 .env
tmux kill-session -t frank 2>/dev/null
tmux new-session -d -s frank -c ~/FRANK_ "./start-bot.sh"
sleep 6
tmux capture-pane -t frank -p | tail -5
echo "Bot start command bhej diya. Telegram me bot ko /start karke dekho."
