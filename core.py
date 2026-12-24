"""Shared hosting logic. Multi-user execution requires a separately secured Docker runner."""
import os
import threading
import json
import scanner
import httpx
import shutil
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

from config import *
from database import Database
from local_runner import LocalRunner
from runner_client import RunnerClient

db = Database()
db.init()
runner = RunnerClient() if RUNNER_MODE == "remote" else LocalRunner()


def allowed(uid):
    """Local mode is owner-only. Remote mode allows any non-suspended user."""
    if db.suspended(uid):
        return False
    if RUNNER_MODE == "remote":
        return True
    return uid == OWNER_ID or (PUBLIC_HOSTING and os.geteuid() == 0)


class Unlimited(int):
    def __str__(self): return "∞"
    def __format__(self, spec): return "∞"


def log(text):
    chat = db.setting("logger") or LOGGER_CHANNEL_ID
    if chat and BOT_TOKEN:
        def send():
            try: httpx.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json={"chat_id": chat, "text": text}, timeout=15)
            except Exception: pass
        threading.Thread(target=send, daemon=True).start()


def add_repo(uid, owner, repo, ref):
    with tempfile.TemporaryDirectory() as t:
        path, size = Path(t) / f"{repo}.zip", 0
        with httpx.stream("GET", f"https://codeload.github.com/{owner}/{repo}/zip/{ref}", timeout=60) as r:
            if r.status_code != 200:
                raise ValueError("Repo नहीं मिला (सिर्फ public repo)।")
            with path.open("wb") as f:
                for chunk in r.iter_bytes():
                    size += len(chunk)
                    if size > MAX_UPLOAD_MB * 1024 * 1024:
                        raise ValueError("Repo बहुत बड़ा है।")
                    f.write(chunk)
        return add_project(uid, path, path.name)


def wanted(pid):
    p = db.get_project(pid)
    return bool(p and (p["status"] in ("running", "deploying")
                       or db.setting(f"autorun:{pid}") == "1"))


def max_projects_for(uid):
    if uid == OWNER_ID:
        return Unlimited(10**9)
    return db.max_projects(uid)


def find_main(d: Path):
    for name in ("main.py", "bot.py", "app.py", "run.py"):
        hits = sorted(scanner.files(d, name), key=lambda p: len(p.parts))
        if hits:
            return hits[0].relative_to(d).as_posix()
    hits = sorted(scanner.files(d, "*.py"), key=lambda p: len(p.parts))
    return hits[0].relative_to(d).as_posix() if hits else None


def add_project(uid, src, filename):
    db.user(uid)
    ext = Path(filename).suffix.lower()
    if ext not in (".py", ".zip"):
        raise ValueError("सिर्फ .py या .zip file भेजें।")

    limit_mb = PREMIUM_MAX_UPLOAD_MB if db.get_plan(uid) == PLAN_PREMIUM else FREE_MAX_UPLOAD_MB
    limit_mb = MAX_UPLOAD_MB if uid == OWNER_ID else min(limit_mb, MAX_UPLOAD_MB)
    if Path(src).stat().st_size > limit_mb * 1024 * 1024:
        raise ValueError(f"File {limit_mb} MB से बड़ी है।")

    max_p = max_projects_for(uid)
    if db.count_projects(uid) >= max_p:
        raise ValueError(f"एक यूजर अधिकतम {max_p} projects होस्ट कर सकता है। Plan upgrade करें।")

    with tempfile.TemporaryDirectory() as t:
        content = Path(t) / "content"
        content.mkdir()
        if ext == ".py":
            shutil.copy2(src, content / "main.py")
        else:
            with zipfile.ZipFile(src) as z:
                infos = z.infolist()
                total = 0
                for i in infos:
                    p = PurePosixPath(i.filename.replace("\\", "/"))
                    if p.is_absolute() or ".." in p.parts:
                        raise ValueError("ZIP में unsafe path है।")
                    total += i.file_size
                    if total > MAX_ZIP_UNPACK_MB * 1024 * 1024:
                        raise ValueError("ZIP extract होने के बाद बहुत बड़ी है।")
                z.extractall(content)

        main = find_main(content)
        if not main:
            raise ValueError("कोई Python startup file नहीं मिली।")

        shutil.rmtree(content / "__MACOSX", ignore_errors=True)
        secrets_found = {}
        for f in list(scanner.files(content, ".env")):
            secrets_found.update(scanner.read_env(f))
            f.unlink()
        info = scanner.prepare(content, main)
        archive = shutil.make_archive(str(Path(t) / "project"), "zip", content)
        pid = db.create_project(uid, Path(filename).stem[:60], main)
        try:
            runner.upload(uid, pid, archive, filename, main)
            for k, v in secrets_found.items():
                if v:
                    db.set_env(uid, k, v, pid)
            db.set_setting(f"scan:{pid}", json.dumps(info))
            log(f"📦 Upload: {filename} → {pid} (user {uid})")
            db.event(pid, uid, "upload", filename)
            db.activity(uid, "upload", f"{filename} → {pid}")
            db.notify(uid, "✅ Project Uploaded", f"Project {Path(filename).stem} uploaded successfully.")
        except Exception:
            db.delete_project(pid)
            raise
    return pid


def control(uid, pid, action):
    p = db.get_project(pid)
    if not p or p["user_id"] != uid:
        raise ValueError("Project नहीं मिला।")

    if action == "logs":
        return runner.logs(uid, pid).get("logs", "")

    if action == "delete":
        runner.delete(uid, pid)
        db.delete_project(pid)
        db.activity(uid, "delete", pid)
        db.notify(uid, "🗑 Project Deleted", f"Project {p['name']} deleted.")
        return "deleted"

    if action not in ("start", "stop", "restart"):
        raise ValueError("गलत action")

    if RUNNER_MODE == "remote" and action in ("start", "restart"):
        result = runner.action(action, uid, pid, env=db.list_env_full(uid, pid))
    else:
        result = runner.action(action, uid, pid)
    status = result.get("status", "unknown")
    db.set_status(pid, status)
    log(f"⚙️ {action}: {p['name']} [{pid}] user {uid} → {status}")
    db.event(pid, uid, action, status)
    db.activity(uid, action, f"{pid} → {status}")

    if action == "start":
        db.set_last_start(pid)
        db.notify(uid, "🚀 Hosting Started", f"Project {p['name']} is now running.")
    elif action == "stop":
        db.set_last_stop(pid)
        db.notify(uid, "⏹ Hosting Stopped", f"Project {p['name']} stopped.")
    elif action == "restart":
        db.set_last_start(pid)
        db.notify(uid, "🔄 Hosting Restarted", f"Project {p['name']} restarted.")

    return status


def projects(uid):
    items = db.list_projects(uid)
    for p in items:
        try:
            live = runner.status(uid, p["project_id"]).get("status", "unknown")
            p["status"] = live
            db.set_status(p["project_id"], live)
        except Exception:
            p["status"] = "unknown"
    return items


def resume():
    for p in db.all_projects():
        if p["status"] in ("running", "deploying"):
            try:
                live = runner.status(p["user_id"], p["project_id"]).get("status")
                if live not in ("running", "restarting"):
                    if RUNNER_MODE == "remote":
                        runner.action("start", p["user_id"], p["project_id"],
                                      env=db.list_env_full(p["user_id"], p["project_id"]))
                    else:
                        runner.action("start", p["user_id"], p["project_id"])
            except Exception as e:
                db.event(p["project_id"], p["user_id"], "recovery_error", str(e))


def health():
    if RUNNER_MODE == "local":
        runner.health()
    else:
        runner._request("GET", "/health")
    return "✅ Hosting service और Runner connection सही हैं।"


def rename(uid, pid, new_name):
    p = db.get_project(pid)
    if not p or p["user_id"] != uid:
        raise ValueError("Project नहीं मिला।")
    if not new_name or len(new_name) < 2:
        raise ValueError("Name बहुत छोटा है।")
    db.rename_project(pid, new_name)
    db.activity(uid, "rename", f"{pid} → {new_name}")
    return new_name
