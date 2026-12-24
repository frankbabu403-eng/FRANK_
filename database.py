import sqlite3
import uuid
import base64
import hashlib
from datetime import datetime
from config import DB_PATH, SECRET_KEY, PLAN_FREE, PLAN_PREMIUM, FREE_MAX_PROJECTS, PREMIUM_MAX_PROJECTS


def _fernet_key():
    """Derive a Fernet-compatible key from SECRET_KEY without extra dependency."""
    dig = hashlib.sha256(SECRET_KEY.encode()).digest()
    return base64.urlsafe_b64encode(dig)


def encrypt_value(plain: str) -> str:
    """Simple reversible obfuscation for env values (XOR + base64)."""
    if not plain:
        return ""
    key = hashlib.sha256(SECRET_KEY.encode()).digest()
    data = plain.encode("utf-8")
    out = bytes(b ^ key[i % len(key)] for i, b in enumerate(data))
    return base64.urlsafe_b64encode(out).decode("ascii")


def decrypt_value(token: str) -> str:
    if not token:
        return ""
    try:
        key = hashlib.sha256(SECRET_KEY.encode()).digest()
        data = base64.urlsafe_b64decode(token.encode("ascii"))
        out = bytes(b ^ key[i % len(key)] for i, b in enumerate(data))
        return out.decode("utf-8")
    except Exception:
        return ""


class Database:
    def connect(self):
        c = sqlite3.connect(DB_PATH, timeout=30)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA busy_timeout=30000")
        return c

    def init(self):
        with self.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT DEFAULT '',
                    first_name TEXT DEFAULT '',
                    plan TEXT DEFAULT 'free',
                    suspended INTEGER DEFAULT 0,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    last_active TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS projects (
                    project_id TEXT PRIMARY KEY,
                    user_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    main_file TEXT NOT NULL DEFAULT 'main.py',
                    status TEXT NOT NULL DEFAULT 'uploaded',
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    last_start TEXT,
                    last_stop TEXT,
                    FOREIGN KEY(user_id) REFERENCES users(user_id)
                );
                CREATE INDEX IF NOT EXISTS idx_projects_user ON projects(user_id);

                CREATE TABLE IF NOT EXISTS env_vars (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    project_id TEXT,
                    key TEXT NOT NULL,
                    value_enc TEXT NOT NULL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(user_id, project_id, key)
                );

                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    project_id TEXT,
                    user_id INTEGER,
                    kind TEXT,
                    details TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS notifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    title TEXT,
                    body TEXT,
                    read INTEGER DEFAULT 0,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS broadcasts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    total INTEGER,
                    sent INTEGER,
                    failed INTEGER,
                    cancelled INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS activity_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER,
                    action TEXT,
                    details TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP
                );
                """
            )

    # ── Users ──────────────────────────────────────────────
    def user(self, uid, username="", first_name=""):
        is_new = self.get_user(uid) is None
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO users(user_id, username, first_name)
                VALUES(?,?,?)
                ON CONFLICT(user_id) DO UPDATE SET
                    username=excluded.username,
                    first_name=excluded.first_name,
                    last_active=CURRENT_TIMESTAMP
                """,
                (uid, username or "", first_name or ""),
            )
        return is_new

    def get_user(self, uid):
        with self.connect() as c:
            r = c.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
            return dict(r) if r else None

    def suspended(self, uid):
        with self.connect() as c:
            r = c.execute("SELECT suspended FROM users WHERE user_id=?", (uid,)).fetchone()
            return bool(r and r[0])

    def set_suspended(self, uid, value):
        with self.connect() as c:
            c.execute("UPDATE users SET suspended=? WHERE user_id=?", (int(value), uid))

    def set_plan(self, uid, plan):
        plan = plan if plan in (PLAN_FREE, PLAN_PREMIUM) else PLAN_FREE
        with self.connect() as c:
            c.execute("UPDATE users SET plan=? WHERE user_id=?", (plan, uid))

    def get_plan(self, uid):
        u = self.get_user(uid)
        return (u or {}).get("plan", PLAN_FREE)

    def max_projects(self, uid):
        plan = self.get_plan(uid)
        return PREMIUM_MAX_PROJECTS if plan == PLAN_PREMIUM else FREE_MAX_PROJECTS

    def users(self):
        with self.connect() as c:
            return [
                dict(x)
                for x in c.execute(
                    "SELECT user_id, username, first_name, plan, suspended FROM users ORDER BY user_id"
                )
            ]

    def all_users(self):
        with self.connect() as c:
            return [dict(x) for x in c.execute(
                "SELECT u.*, COUNT(p.project_id) AS n FROM users u "
                "LEFT JOIN projects p ON p.user_id=u.user_id "
                "GROUP BY u.user_id ORDER BY u.user_id")]

    def suspend(self, uid, value):
        if not self.get_user(uid):
            return False
        self.set_suspended(uid, value)
        return True

    def get(self, key, default=None):
        return self.setting(key, default)

    def put(self, key, value):
        self.set_setting(key, value)

    def all_users_count(self):
        with self.connect() as c:
            return c.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    # ── Projects ───────────────────────────────────────────
    def create_project(self, uid, name, main):
        pid = uuid.uuid4().hex[:12]
        with self.connect() as c:
            c.execute(
                "INSERT INTO projects(project_id, user_id, name, main_file) VALUES(?,?,?,?)",
                (pid, uid, name, main),
            )
        return pid

    def get_project(self, pid):
        with self.connect() as c:
            r = c.execute("SELECT * FROM projects WHERE project_id=?", (pid,)).fetchone()
            return dict(r) if r else None

    def list_projects(self, uid):
        with self.connect() as c:
            return [
                dict(x)
                for x in c.execute(
                    "SELECT * FROM projects WHERE user_id=? ORDER BY created_at DESC", (uid,)
                )
            ]

    def all_projects(self):
        with self.connect() as c:
            return [dict(x) for x in c.execute("SELECT * FROM projects ORDER BY created_at DESC")]

    def count_projects(self, uid):
        with self.connect() as c:
            return c.execute(
                "SELECT COUNT(*) FROM projects WHERE user_id=?", (uid,)
            ).fetchone()[0]

    def set_status(self, pid, status):
        with self.connect() as c:
            c.execute(
                "UPDATE projects SET status=?, updated_at=CURRENT_TIMESTAMP WHERE project_id=?",
                (status, pid),
            )

    def set_last_start(self, pid):
        with self.connect() as c:
            c.execute(
                "UPDATE projects SET last_start=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP WHERE project_id=?",
                (pid,),
            )

    def set_last_stop(self, pid):
        with self.connect() as c:
            c.execute(
                "UPDATE projects SET last_stop=CURRENT_TIMESTAMP, updated_at=CURRENT_TIMESTAMP WHERE project_id=?",
                (pid,),
            )

    def rename_project(self, pid, new_name):
        with self.connect() as c:
            c.execute(
                "UPDATE projects SET name=?, updated_at=CURRENT_TIMESTAMP WHERE project_id=?",
                (new_name[:60], pid),
            )

    def delete_project(self, pid):
        with self.connect() as c:
            c.execute("DELETE FROM events WHERE project_id=?", (pid,))
            c.execute("DELETE FROM env_vars WHERE project_id=?", (pid,))
            c.execute("DELETE FROM projects WHERE project_id=?", (pid,))

    # ── Environment Variables ──────────────────────────────
    def set_env(self, uid, key, value, project_id=None):
        key = key.strip().upper()
        if not key.replace("_", "").isalnum() or key[0].isdigit():
            raise ValueError("Variable naam galat hai")
        enc = encrypt_value(value)
        with self.connect() as c:
            c.execute("DELETE FROM env_vars WHERE user_id=? AND project_id IS ? AND key=?",
                      (uid, project_id, key))
            c.execute(
                """
                INSERT INTO env_vars(user_id, project_id, key, value_enc)
                VALUES(?,?,?,?)
                ON CONFLICT(user_id, project_id, key) DO UPDATE SET value_enc=excluded.value_enc
                """,
                (uid, project_id, key, enc),
            )

    def get_env(self, uid, key, project_id=None):
        with self.connect() as c:
            r = c.execute(
                "SELECT value_enc FROM env_vars WHERE user_id=? AND project_id IS ? AND key=?",
                (uid, project_id, key.strip().upper()),
            ).fetchone()
            return decrypt_value(r[0]) if r else None

    def list_env(self, uid, project_id=None):
        with self.connect() as c:
            rows = c.execute(
                "SELECT id, key, created_at FROM env_vars WHERE user_id=? AND project_id IS ? ORDER BY key",
                (uid, project_id),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_env_full(self, uid, project_id=None):
        """Return decrypted env dict for runner injection. Owner-scoped."""
        with self.connect() as c:
            rows = c.execute(
                "SELECT key, value_enc FROM env_vars WHERE user_id=? AND (project_id IS ? OR project_id IS NULL) "
                "ORDER BY (project_id IS NOT NULL), id",
                (uid, project_id),
            ).fetchall()
            return {r["key"]: decrypt_value(r["value_enc"]) for r in rows}

    def delete_env(self, uid, env_id):
        with self.connect() as c:
            c.execute("DELETE FROM env_vars WHERE id=? AND user_id=?", (env_id, uid))

    # ── Events / Activity ──────────────────────────────────
    def event(self, pid, uid, kind, details=""):
        with self.connect() as c:
            c.execute(
                "INSERT INTO events(project_id, user_id, kind, details) VALUES(?,?,?,?)",
                (pid, uid, kind, str(details)[:4000]),
            )

    def activity(self, uid, action, details=""):
        with self.connect() as c:
            c.execute(
                "INSERT INTO activity_logs(user_id, action, details) VALUES(?,?,?)",
                (uid, action, str(details)[:2000]),
            )

    # ── Notifications ──────────────────────────────────────
    def notify(self, uid, title, body):
        with self.connect() as c:
            c.execute(
                "INSERT INTO notifications(user_id, title, body) VALUES(?,?,?)",
                (uid, title, body),
            )

    def list_notifications(self, uid, limit=20):
        with self.connect() as c:
            return [
                dict(x)
                for x in c.execute(
                    "SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT ?",
                    (uid, limit),
                )
            ]

    def mark_notifications_read(self, uid):
        with self.connect() as c:
            c.execute("UPDATE notifications SET read=1 WHERE user_id=?", (uid,))

    # ── Stats / Broadcast ──────────────────────────────────
    def stats(self):
        with self.connect() as c:
            return {
                "users": c.execute("SELECT COUNT(*) FROM users").fetchone()[0],
                "projects": c.execute("SELECT COUNT(*) FROM projects").fetchone()[0],
                "running": c.execute(
                    "SELECT COUNT(*) FROM projects WHERE status='running'"
                ).fetchone()[0],
                "premium": c.execute(
                    "SELECT COUNT(*) FROM users WHERE plan='premium'"
                ).fetchone()[0],
                "suspended": c.execute(
                    "SELECT COUNT(*) FROM users WHERE suspended=1"
                ).fetchone()[0],
            }

    def save_broadcast(self, total, sent, failed, cancelled=0):
        with self.connect() as c:
            c.execute(
                "INSERT INTO broadcasts(total, sent, failed, cancelled) VALUES(?,?,?,?)",
                (total, sent, failed, cancelled),
            )

    def setting(self, key, default=None):
        with self.connect() as c:
            r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
            return r[0] if r else default

    def set_setting(self, key, value):
        with self.connect() as c:
            c.execute(
                "INSERT INTO settings(key, value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, str(value)),
            )
