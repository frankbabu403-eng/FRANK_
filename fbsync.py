"""Firebase Realtime Database backup/restore: /frank/users/<user_id>/...
Needs FIREBASE_SECRET so the database rules can stay locked."""
import asyncio, base64, hashlib, io, json, logging, os, tempfile, zipfile
from pathlib import Path
import httpx
import core
from config import FIREBASE_URL, FIREBASE_SECRET, RUNNER_MODE

MAX_ZIP = 5 * 1024 * 1024
TABLES = ("projects", "env_vars")
_hashes = {}
enabled = bool(FIREBASE_URL and FIREBASE_SECRET)


def _req(method, path, data=None):
    r = httpx.request(method, f"{FIREBASE_URL}/frank/{path}.json",
                      params={"auth": FIREBASE_SECRET}, json=data, timeout=60)
    if r.is_error:  # never include the URL, it carries the secret
        raise RuntimeError(f"Firebase HTTP {r.status_code}")
    return r.json()


def _rows(sql, args=()):
    with core.db.connect() as c:
        return [dict(x) for x in c.execute(sql, args)]


def _insert(table, row):
    with core.db.connect() as c:
        c.execute(f"INSERT OR IGNORE INTO {table}({','.join(row)}) VALUES({','.join('?' * len(row))})",
                  list(row.values()))


def _zip(pid):
    if RUNNER_MODE != "local":
        return None
    root = core.runner._dir(pid)
    if not root.is_dir():
        return None
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(root.rglob("*")):
            rel = p.relative_to(root)
            if p.is_file() and not p.is_symlink() and rel.parts[0] not in (".deps", ".log", ".pid") \
                    and "__pycache__" not in rel.parts:
                z.writestr(zipfile.ZipInfo(rel.as_posix()), p.read_bytes(), zipfile.ZIP_DEFLATED)
    data = buf.getvalue()
    return base64.b64encode(data).decode() if len(data) <= MAX_ZIP else None


def backup():
    for u in _rows("SELECT * FROM users"):
        uid = u["user_id"]
        node = {"profile": u}
        for t in TABLES:
            node[t] = _rows(f"SELECT * FROM {t} WHERE user_id=?", (uid,))
        node["files"] = {p["project_id"]: z for p in node["projects"] if (z := _zip(p["project_id"]))}
        node["autorun"] = [p["project_id"] for p in node["projects"] if core.wanted(p["project_id"])]
        for p in node["projects"]:  # ignore fields that change on every status check
            p.pop("updated_at", None)
        h = hashlib.sha256(json.dumps(node, sort_keys=True).encode()).hexdigest()
        if _hashes.get(uid) != h:
            _req("PUT", f"users/{uid}", node)
            _hashes[uid] = h
    video = core.db.setting("welcome_video")
    if video:
        _req("PUT", "settings", {"welcome_video": video})


def restore():
    """Fill an empty local database (for example after a redeploy)."""
    if _rows("SELECT 1 FROM users LIMIT 1"):
        return
    video = (_req("GET", "settings") or {}).get("welcome_video")
    if video:
        core.db.set_setting("welcome_video", video)
    for node in (_req("GET", "users") or {}).values():
        _insert("users", node["profile"])
        for t in TABLES:
            for row in node.get(t, []):
                _insert(t, row)
        for p in node.get("projects", []):
            pid = p["project_id"]
            blob = node.get("files", {}).get(pid)
            if blob and RUNNER_MODE == "local" and not core.runner._dir(pid).exists():
                with tempfile.TemporaryDirectory() as t:
                    f = Path(t) / "p.zip"
                    f.write_bytes(base64.b64decode(blob))
                    core.runner.upload(p["user_id"], pid, f, p["name"], p["main_file"])
        for pid in node.get("autorun", []):
            core.db.set_setting(f"autorun:{pid}", "1")


async def loop():
    while enabled:
        try:
            await asyncio.to_thread(backup)
        except Exception as e:
            logging.warning("Firebase backup failed: %s", e)
        await asyncio.sleep(60)
