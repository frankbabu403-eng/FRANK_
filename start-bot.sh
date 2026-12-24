#!/bin/bash
cd ~/FRANK_
set -a; . ./.env; set +a
exec .venv/bin/python service.py
