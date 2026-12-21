# FRANK HACKER PYTHON HOSTING — Auto Deployment Edition

## What this build does
- Telegram bot with `.py` and `.zip` upload buttons.
- SQLite user/project database.
- Per-user project ownership checks.
- Render-hosted Mini App with Telegram WebApp `initData` validation.
- Remote Docker runner API for project execution, logs, status and deletion.
- ZIP path traversal checks and resource-limited runner containers.

## Important architecture / no magic hosting
Render runs the Telegram control bot and Mini App. It does **not** automatically provide a Docker daemon or a secure environment for arbitrary uploaded Python code. Therefore execution is delegated to the private Runner API. The Runner must run on a Linux VPS (or another provider that supports Docker). Set `RUNNER_API_URL` and `RUNNER_API_TOKEN` in Render. There is no way for the app to auto-discover a random VPS or hosting account without credentials/API access.

Do not expose the Runner API publicly without TLS, firewall rules and a strong token. Docker socket access is highly privileged. This sample runner is a functional baseline, not a hardened public multi-tenant cloud; have it security-reviewed before accepting untrusted uploads.

## Deploy control panel on Render
1. Upload this project to a Git provider or use Render Blueprint import.
2. Create a Web Service from `render.yaml`. The `service.py` launcher runs Telegram polling and the Mini App API together.
3. Set `BOT_TOKEN`, `OWNER_ID`, `RUNNER_API_URL`, `RUNNER_API_TOKEN`.
4. After Render gives the service URL, set `MINI_APP_URL` to `https://YOUR-SERVICE.onrender.com/` and redeploy. The included persistent disk stores SQLite data across deploys.
5. In BotFather, configure the bot's menu button to the Mini App URL if desired.
6. For persistent SQLite on Render, attach a persistent disk and set `DATA_DIR` to its mount path. A local filesystem can be reset on redeploy/restart. A managed Postgres database is preferable for production.

## Deploy Runner on a Docker VPS
1. Install Docker Engine + Compose plugin on a Linux VPS.
2. Copy the project to the VPS.
3. Create `.env` with a long random `RUNNER_API_TOKEN`.
4. Build and run the runner API. Example:
   `docker compose -f docker-compose.runner.yml up -d --build`
5. Put the API behind HTTPS (reverse proxy) and firewall it so only the Render service can reach it where practical.
6. Set `RUNNER_API_URL=https://your-runner-domain` and the same `RUNNER_API_TOKEN` on Render.

## Bot configuration
Required: `BOT_TOKEN`, numeric `OWNER_ID`.
Optional: `CHANNEL_ID` and `CHANNEL_URL` for membership verification, `MINI_APP_URL`, `SUPPORT_URL`.
API ID/API Hash are not required for the Telegram Bot API. They are only needed for MTProto user-client features, which this project does not use.

## Start bot locally / VPS
`pip install -r requirements.txt`
`python main.py`

## File support and limits
- Single `.py` uploads are normalized to `main.py`.
- ZIP projects may contain `main.py`, `bot.py`, `app.py`, `run.py`, or another `.py` file; `requirements.txt` is installed at runner startup.
- Telegram Bot API and platform upload limits apply. "Unlimited file size" cannot be guaranteed.
- Per-user project quotas and per-container CPU/RAM/PID limits are configurable. Removing limits is unsafe and can crash the host.

## Current scope
This is an integrated starter release, not every item from the original wishlist. The current Mini App is read-only project listing; start/stop/logs are available in Telegram. The runner API currently provides upload/start/stop/restart/status/logs/delete. Advanced file editing, env-var UI, live streaming logs, crash DM alerts, backups, full admin moderation, and automatic restart policies still require implementation. Do not treat those features as present.

## Troubleshooting
- `Runner connection failed`: verify `RUNNER_API_URL`, TLS, firewall and shared `RUNNER_API_TOKEN`.
- `401 Unauthorized`: runner and Render token values must match.
- `Docker unavailable`: runner must be on a Linux host with Docker Engine.
- `ModuleNotFoundError`: add the import's package to `requirements.txt` in the uploaded project.
- Mini App authentication failed: open the app inside Telegram, set the exact HTTPS URL in `MINI_APP_URL`, and ensure bot token matches.
