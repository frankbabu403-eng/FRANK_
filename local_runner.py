"""Local runner: every project runs as its own unprivileged Linux user (needs root).
This protects files/tokens between users. It is not a VM-grade sandbox."""
import os, shutil, signal, subprocess, sys, time, zipfile
from pathlib import Path
from config import DATA_DIR

ROOT = DATA_DIR / "projects"   # user-owned code
META = DATA_DIR / "meta"       # root-only logs and ids
MARK = "__FH_RUN__"
IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0


class LocalRunner:
    def __init__(self):
        ROOT.mkdir(parents=True, exist_ok=True)
        META.mkdir(parents=True, exist_ok=True)
        os.chmod(DATA_DIR, 0o711); os.chmod(ROOT, 0o711); os.chmod(META, 0o700)
        for f in DATA_DIR.glob("hosting.sqlite3*"):
            os.chmod(f, 0o600)
        self.procs, self.started = {}, {}

    def _dir(self, pid, base=ROOT):
        if len(pid) != 12 or any(c not in "0123456789abcdef" for c in pid):
            raise ValueError("Invalid project ID")
        return base / pid

    def _uid(self, pid):
        f = self._dir(pid, META) / "uid"
        if not f.is_file():
            used = [int(x.read_text()) for x in META.glob("*/uid")]
            f.parent.mkdir(exist_ok=True)
            f.write_text(str(max(used, default=20000) + 1))
        return int(f.read_text())

    def upload(self, uid, pid, archive, name, main):
        d = self._dir(pid); d.mkdir(parents=True)
        with zipfile.ZipFile(archive) as z:
            for i in z.infolist():
                parts = i.filename.replace("\\", "/").split("/")
                if i.filename.startswith(("/", "\\")) or ".." in parts:
                    raise ValueError("Unsafe ZIP path")
            z.extractall(d)

    def _kill(self, pid):
        p = self.procs.pop(pid, None)
        if p:
            try: os.killpg(p.pid, signal.SIGKILL)
            except OSError: pass
            p.wait()
        if IS_ROOT:  # catch detached children too
            u = self._uid(pid)
            for x in Path("/proc").glob("[0-9]*"):
                try:
                    if x.stat().st_uid == u: os.kill(int(x.name), signal.SIGKILL)
                except OSError: pass

    def action(self, action, uid, pid):
        self._kill(pid)
        if action == "stop":
            return {"status": "stopped"}
        from database import Database
        db = Database()
        d = self._dir(pid)
        main = (d / db.get_project(pid)["main_file"]).resolve()
        if not main.is_relative_to(d.resolve()) or not main.is_file():
            raise RuntimeError("Startup file नहीं मिली।")
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(d),
               "PYTHONPATH": str(d / ".deps"), "PYTHONUNBUFFERED": "1"}
        env.update(db.list_env_full(uid, None))
        env.update(db.list_env_full(uid, pid))
        req = main.parent / "requirements.txt"
        run = ["-u", str(main)]
        cwd = main.parent
        if main.name == "__main__.py" and main.parent != d.resolve():
            run, cwd = ["-u", "-m", main.parent.name], main.parent.parent
            req = cwd / "requirements.txt"
        env["PYTHONPATH"] += os.pathsep + str(cwd)
        env.update({"LANG": "C.UTF-8", "PYTHONIOENCODING": "utf-8"})
        pip = '"$0" -m pip install --no-cache-dir --progress-bar off --upgrade --target "$HOME/.deps"'
        script = ('req="$1"; shift; if [ -n "$req" ]; then echo "[1/2] Requirements install"; '
                  f'{pip} -r "$req" || {{ echo "एक-एक करके install हो रहा है"; '
                  f'while IFS= read -r l || [ -n "$l" ]; do case "$l" in ""|-*) ;; *) {pip} "$l" || echo "SKIP: $l";; esac; done < "$req"; }}; fi; '
                  f'echo "[2/2] Bot start"; echo {MARK}; exec "$0" "$@"')
        kw = {}
        if IS_ROOT:
            for folder in (Path(sys.prefix), DATA_DIR):
                for x in (folder, *folder.parents):
                    if not x.stat().st_mode & 0o001:
                        raise RuntimeError(f"{x} बंद folder है, बॉट user अंदर नहीं जा सकता। sudo bash install.sh चलाएँ।")
            u = self._uid(pid)
            for base, dirs, files in os.walk(d):
                for n in dirs + files:
                    os.lchown(os.path.join(base, n), u, u)
            os.chown(d, u, u); os.chmod(d, 0o700)
            import resource
            def limits():
                resource.setrlimit(resource.RLIMIT_NPROC, (128, 128))
                resource.setrlimit(resource.RLIMIT_FSIZE, (200 << 20, 200 << 20))
            kw = {"user": u, "group": u, "extra_groups": [], "preexec_fn": limits}
        log = self._dir(pid, META); log.mkdir(exist_ok=True)
        with open(log / "log", "wb") as out:
            self.procs[pid] = subprocess.Popen(
                ["sh", "-c", script, sys.executable, str(req) if req.is_file() else "", *run],
                cwd=str(cwd), env=env, stdout=out, stderr=subprocess.STDOUT,
                start_new_session=True, **kw)
        self.started.pop(pid, None)
        return {"status": "deploying"}

    def _read(self, pid):
        f = self._dir(pid, META) / "log"
        if not f.is_file(): return ""
        with f.open("rb") as h:
            head = h.read(2_000_000)
            h.seek(max(0, f.stat().st_size - 8000))
            return head, h.read().decode(errors="ignore")

    def status(self, uid, pid):
        p = self.procs.get(pid)
        if p is None: return {"status": "stopped"}
        code = p.poll()
        if code is not None:
            return {"status": "finished" if code == 0 else "crashed"}
        r = self._read(pid)
        if r and MARK.encode() in r[0]:
            if time.time() - self.started.setdefault(pid, time.time()) >= 8:
                return {"status": "running"}
        return {"status": "deploying"}

    def logs(self, uid, pid):
        r = self._read(pid)
        return {"logs": r[1].replace(MARK + "\n", "") if r else ""}

    def delete(self, uid, pid):
        self._kill(pid)
        shutil.rmtree(self._dir(pid), ignore_errors=True)
        shutil.rmtree(self._dir(pid, META), ignore_errors=True)

    def health(self):
        return True
