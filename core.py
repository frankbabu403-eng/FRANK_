"""Logic shared by the bot and the Mini App."""
import shutil, tempfile, zipfile
from pathlib import Path, PurePosixPath
from config import *
from database import Database
from local_runner import LocalRunner
from runner_client import RunnerClient

db = Database(); db.init()
runner = RunnerClient() if RUNNER_MODE == "remote" else LocalRunner()

def allowed(uid):
    if db.suspended(uid):
        return False
    return RUNNER_MODE == "remote" or uid == OWNER_ID

def find_main(d):
    for name in ("main.py", "bot.py", "app.py", "run.py", "*.py"):
        hits = sorted(d.rglob(name), key=lambda p: len(p.parts))
        if hits:
            return hits[0].relative_to(d).as_posix()

def add_project(uid, src, filename):
    ext = Path(filename).suffix.lower()
    if ext not in (".py", ".zip"):
        raise ValueError("सिर्फ .py या .zip file भेजें।")
    if Path(src).stat().st_size > MAX_UPLOAD_MB * 1024 * 1024:
        raise ValueError(f"File {MAX_UPLOAD_MB} MB से बड़ी है।")
    if uid != OWNER_ID and db.count_projects(uid) >= MAX_PROJECTS_PER_USER:
        raise ValueError("Project limit पूरी हो गई।")
    with tempfile.TemporaryDirectory() as t:
        content = Path(t) / "content"; content.mkdir()
        if ext == ".py":
            shutil.copy(src, content / "main.py")
        else:
            with zipfile.ZipFile(src) as z:
                infos = z.infolist()
                for i in infos:
                    p = PurePosixPath(i.filename)
                    if p.is_absolute() or ".." in p.parts:
                        raise ValueError("ZIP में unsafe path है।")
                if sum(i.file_size for i in infos) > MAX_ZIP_UNPACK_MB * 1024 * 1024:
                    raise ValueError("ZIP बहुत बड़ी है।")
                z.extractall(content)
        main = find_main(content)
        if not main:
            raise ValueError("कोई Python file नहीं मिली।")
        archive = shutil.make_archive(str(Path(t) / "p"), "zip", content)
        pid = db.create_project(uid, Path(filename).stem[:40], main)
        try:
            runner.upload(uid, pid, archive, filename, main)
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
        runner.delete(uid, pid); db.delete_project(pid)
        return "deleted"
    if action not in ("start", "stop", "restart"):
        raise ValueError("गलत action")
    status = runner.action(action, uid, pid).get("status", "unknown")
    db.set_status(pid, status)
    return status

def projects(uid):
    items = db.list_projects(uid)
    for p in items:
        try:
            live = runner.status(uid, p["project_id"])["status"]
            # keep "running" in DB after a restart so resume() can see it
            if not (live == "stopped" and p["status"] == "running"):
                db.set_status(p["project_id"], live)
            p["status"] = live
        except Exception:
            p["status"] = "unknown"
    return items

def resume():
    """Restart projects that were running before the service restarted."""
    if RUNNER_MODE != "local":
        return
    for p in db.list_projects(OWNER_ID):
        if p["status"] == "running":
            try:
                control(OWNER_ID, p["project_id"], "start")
            except Exception:
                db.set_status(p["project_id"], "crashed")

def health():
    if RUNNER_MODE == "local":
        runner.health()
    else:
        runner._request("GET", "/health")
    return "✅ Hosting successful — काम कर रही है"
