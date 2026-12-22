"""Shared hosting logic. Multi-user execution requires a separately secured Docker runner."""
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
    return uid == OWNER_ID or db.get_plan(uid) == "unlimited"


def wanted(pid):
    return db.setting(f"autorun:{pid}") == "1"


def max_projects_for(uid):
    return db.max_projects(uid)


def find_main(d: Path):
    for name in ("main.py", "bot.py", "app.py", "run.py"):
        hits = sorted(d.rglob(name), key=lambda p: len(p.parts))
        if hits:
            return hits[0].relative_to(d).as_posix()
    hits = sorted(d.rglob("*.py"), key=lambda p: len(p.parts))
    return hits[0].relative_to(d).as_posix() if hits else None


def add_project(uid, src, filename):
    db.user(uid)
    ext = Path(filename).suffix.lower()
    if ext not in (".py", ".zip"):
        raise ValueError("Send only .py or .zip files.")

    limit_mb = PREMIUM_MAX_UPLOAD_MB if uid == OWNER_ID or db.get_plan(uid) in (PLAN_PREMIUM, "unlimited") else FREE_MAX_UPLOAD_MB
    limit_mb = min(limit_mb, MAX_UPLOAD_MB)
    if Path(src).stat().st_size > limit_mb * 1024 * 1024:
        raise ValueError(f"File {limit_mb} MB limit exceeded.")

    max_p = max_projects_for(uid)
    if db.count_projects(uid) >= max_p:
        raise ValueError(f"You can host up to {max_p} projects. Upgrade your plan.")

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
                        raise ValueError("ZIP has an unsafe path.")
                    total += i.file_size
                    if total > MAX_ZIP_UNPACK_MB * 1024 * 1024:
                        raise ValueError("ZIP is too large when extracted.")
                z.extractall(content)

        main = find_main(content)
        if not main:
            raise ValueError("No Python startup file found.")

        archive = shutil.make_archive(str(Path(t) / "project"), "zip", content)
        pid = db.create_project(uid, Path(filename).stem[:60], main)
        try:
            runner.upload(uid, pid, archive, filename, main)
            # inject user env vars if runner supports it later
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
        raise ValueError("Project not found.")

    if action == "logs":
        return runner.logs(uid, pid).get("logs", "")

    if action == "delete":
        db.set_setting(f"autorun:{pid}", "0")
        runner.delete(uid, pid)
        db.delete_project(pid)
        db.activity(uid, "delete", pid)
        db.notify(uid, "🗑 Project Deleted", f"Project {p['name']} deleted.")
        return "deleted"

    if action not in ("start", "stop", "restart"):
        raise ValueError("Invalid action")

    result = runner.action(action, uid, pid)
    db.set_setting(f"autorun:{pid}", "0" if action == "stop" else "1")
    status = result.get("status", "unknown")
    db.set_status(pid, status)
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
        if wanted(p["project_id"]) and not db.suspended(p["user_id"]):
            try:
                live = runner.status(p["user_id"], p["project_id"]).get("status")
                if live not in ("running", "restarting"):
                    runner.action("start", p["user_id"], p["project_id"])
            except Exception as e:
                db.event(p["project_id"], p["user_id"], "recovery_error", str(e))


def health():
    if RUNNER_MODE == "local":
        runner.health()
    else:
        runner._request("GET", "/health")
    return "✅ Hosting service and runner are working."


def rename(uid, pid, new_name):
    p = db.get_project(pid)
    if not p or p["user_id"] != uid:
        raise ValueError("Project not found.")
    if not new_name or len(new_name) < 2:
        raise ValueError("Name is too short.")
    db.rename_project(pid, new_name)
    db.activity(uid, "rename", f"{pid} → {new_name}")
    return new_name
