# 👑 FRANK HOSTING BOT ❤️ — Pro Edition

Telegram bot + FastAPI Telegram Mini App + optional remote Docker execution runner.

## Important architecture and safety notes

- `RUNNER_MODE=local` is **owner-only** and is not a sandbox. Do not enable public multi-user execution in local mode.
- For multi-user hosting, deploy `runner_api.py` on a dedicated Linux VPS with Docker. Keep the Runner API behind HTTPS/reverse proxy and firewall it; do not expose the Docker socket or an unauthenticated API publicly.
- The bot/dashboard and project runner are separate services. Render/Railway can host the bot/dashboard, while the Docker runner generally belongs on a VPS with Docker access.
- A URL alone cannot reliably identify every provider. The app uses platform-provided environment metadata where available and otherwise requires an explicit public HTTPS URL.
- Render free services may sleep and do not provide durable local files. Use a persistent disk/paid service or an external database/storage. A disk is mounted at `/var/data` in the included Render blueprint.
- Heroku availability and plan/runtime requirements can change; deploy only if the account and region support the required service.

## Deploy bot/dashboard on Render

1. Push this project to a private/public Git repository.
2. Create a Render Web Service from the repository (Docker runtime).
3. Add `BOT_TOKEN`, `OWNER_ID`, `OWNER_USERNAME`, `SUPPORT_URL`, and `RUNNER_API_URL` / `RUNNER_API_TOKEN` in Environment.
4. Attach a persistent disk mounted at `/var/data`; set `DATA_DIR=/var/data`.
5. Set `MINI_APP_URL` to the public HTTPS service URL (or use the Render-provided `RENDER_EXTERNAL_URL`).
6. Deploy. Open `/health` to check the web service.

## Deploy the isolated Runner on a Linux VPS

1. Install Docker Engine and Docker Compose plugin on a dedicated VPS.
2. Copy the repository to the VPS.
3. Create a strong random `RUNNER_API_TOKEN` (at least 32 random bytes).
4. Configure `RUNNER_DATA`, `PROJECT_MEMORY`, `PROJECT_CPU`, and `PROJECT_PIDS` in the Compose environment.
5. Run `docker compose -f docker-compose.runner.yml up -d --build`.
6. Put the API behind TLS and restrict inbound access to the bot service. The sample Compose binds port 8081 to localhost.
7. Set the bot service `RUNNER_MODE=remote`, `RUNNER_API_URL=https://your-runner-domain`, and the same `RUNNER_API_TOKEN`.

## Local owner-only mode

Set `RUNNER_MODE=local` and omit runner URL/token. Only `OWNER_ID` can upload and execute projects. Local execution is not a sandbox; do not grant it to other users.

## Mini App

Set `MINI_APP_URL` to the public HTTPS URL of this FastAPI service and ensure the bot has permission to set its menu button. Telegram WebApp `initData` is validated server-side. Do not expose API endpoints to unauthenticated callers.

## User message logger

Set `LOGGER_CHANNEL_ID` to a channel ID where the bot is an administrator with permission to post. The bot forwards user messages and sends a short metadata header. Tell users in your bot privacy notice that messages may be forwarded to the operator. Do not log passwords, tokens, or other secrets.

## Supported configuration

See `.env.example`. Default per-user project limit is 2. Supported upload types are `.py` and `.zip`; ZIP files must contain a Python entry file and may include `requirements.txt`.

## Limitations

This project cannot make arbitrary hosting providers run a service simply by detecting their URL. Each provider needs a real deployment environment and compatible permissions. Docker-based multi-user code execution requires a properly secured, separately operated Linux runner. No platform can guarantee 24/7 uptime on a sleeping/free tier.

## Step by step (नया update)
1. इस folder को **private** GitHub repo में upload करें, फिर Render में deploy करें।
2. Environment में BOT_TOKEN, OWNER_ID, LOGGER_CHANNEL_ID, MINI_APP_URL (इसी service का URL) डालें।
3. Bot को logger channel का admin बनाएँ: Post, Pin और Delete permission दें। Backup इसी channel में pin होता है, इसलिए channel private रखें और दूसरा message pin न करें।
4. Welcome video: /setvideo <URL>, या video पर reply करके /setvideo.
5. Public users: RUNNER_MODE=remote और VPS पर Docker runner। सिर्फ भरोसेमंद लोगों के लिए local mode में /allow <user_id>, हटाने को /deny <user_id>.
