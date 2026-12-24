#!/bin/bash
cd ~/FRANK_
set -a; . ./.env; set +a
exec .venv/bin/uvicorn runner_api:app --host 127.0.0.1 --port 8081
