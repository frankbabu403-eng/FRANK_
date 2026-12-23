# 👑 FRANK PREMIUM HOSTING ❤️

**Complete Telegram Python Hosting Platform**

Bot + Premium Mini App + Plans + Env Vars + Admin Panel + Optional Docker Runner

Developer: **FRANK HACKER**

---

## Features Implemented

### User
- 👑 Premium welcome + colorful inline keyboards
- 📤 Upload `.py` / `.zip` (auto extract, main file detect)
- ▶️ Start / ⏹ Stop / 🔄 Restart / 📋 Live Logs
- 📊 Personal dashboard (projects, running, plan)
- 📂 Multi-project management
- ✏️ Rename project
- 🔐 Environment variables manager (encrypted at rest)
- 🔔 In-bot notifications (upload, start, stop, crash)
- 💎 Free / Premium plan limits
- 🌈 Telegram Mini App (colorful web dashboard)
- 📖 Guide, Support, Developer links

### Admin (Owner)
- 👥 All users list
- 📊 Global statistics
- 🟢 Running / 🔴 Stopped projects
- 📢 Broadcast
- 🚫 Ban / ✅ Unban (`/ban`, `/unban`)
- 💎 Set plan (`/setplan USER_ID premium|free`)
- ⚙️ Plan limits configuration via env

### Security
- Local mode = **owner only** (not a sandbox)
- Remote mode = Docker runner (isolated containers)
- ZIP path traversal protection
- Ownership checks on every action
- WebApp initData HMAC validation
- Env values encrypted at rest
- Secrets never shown in logs UI

---

## Architecture

| Component | Role |
|-----------|------|
| `service.py` | Starts bot + FastAPI Mini App together |
| `main.py` | Telegram bot handlers & premium UI |
| `webapp.py` + `index.html` | Telegram Mini App |
| `core.py` | Business logic |
| `database.py` | SQLite (users, projects, env, plans, notifications) |
| `local_runner.py` | Owner-only local process runner |
| `runner_api.py` | Docker-based isolated runner (deploy on VPS) |
| `runner_client.py` | HTTP client to remote runner |

---

## Deploy Bot + Mini App (Render)

1. Push repo to GitHub
2. Create Web Service (Docker)
3. Set env vars from `.env.example`
4. Attach persistent disk at `/var/data` → `DATA_DIR=/var/data`
5. Set `MINI_APP_URL` to public HTTPS URL
6. Deploy → open `/health`

## Deploy Docker Runner (VPS) for multi-user

```bash
# On Linux VPS with Docker
export RUNNER_API_TOKEN=$(openssl rand -hex 32)
docker compose -f docker-compose.runner.yml up -d --build
```

Then set bot:
```
RUNNER_MODE=remote
RUNNER_API_URL=https://your-runner
RUNNER_API_TOKEN=...
```

---

## Local test (owner only)

```bash
export BOT_TOKEN=...
export OWNER_ID=your_id
export RUNNER_MODE=local
python service.py
```

---

## Commands

| Command | Who | Description |
|---------|-----|-------------|
| `/start` | All | Welcome + menu |
| `/new` | All | Upload project |
| `/projects` | All | List projects |
| `/dashboard` | All | Personal dashboard |
| `/premium` | All | Plan info |
| `/settings` | All | Account settings |
| `/guide` | All | How to use |
| `/health` | All | Runner check |
| `/broadcast` | Owner | Broadcast message |
| `/ban USER_ID` | Owner | Suspend user |
| `/unban USER_ID` | Owner | Restore user |
| `/setplan USER_ID premium` | Owner | Upgrade plan |
| `/cancel` | All | Cancel current flow |

---

## Important Notes

- **Do not** claim unlimited hosting.
- Payment integration is optional — never mark premium without verified payment or admin action.
- Local runner is **not** multi-user safe.
- Real isolation requires the remote Docker runner on a dedicated VPS.
- Free cloud tiers may sleep; use persistent disk.

---

**FRANK PREMIUM HOSTING ❤️** · Built for public Telegram Python hosting
