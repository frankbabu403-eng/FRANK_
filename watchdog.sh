#!/bin/bash
cd ~/FRANK_ || exit 0
curl -s -m 3 http://127.0.0.1:8081/health >/dev/null || { tmux kill-session -t frank-runner 2>/dev/null; tmux new-session -d -s frank-runner -c ~/FRANK_ ./start-runner.sh; }
curl -s -m 3 http://127.0.0.1:10000/health >/dev/null || { tmux kill-session -t frank 2>/dev/null; tmux new-session -d -s frank -c ~/FRANK_ ./start-bot.sh; }
tmux has-session -t frank-tunnel 2>/dev/null || tmux new-session -d -s frank-tunnel -c ~/FRANK_ ./start-tunnel.sh
