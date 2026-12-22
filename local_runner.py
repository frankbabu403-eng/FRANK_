"""Owner-only local runner. Not a security sandbox; use remote Docker runner for multi-user hosting."""
import os
import shutil
import signal
import subprocess
import sys
import zipfile
from pathlib import Path

from config import DATA_DIR

ROOT = DATA_DIR / "projects"


class LocalRunner:
    def __init__(self):
        ROOT.mkdir(parents=True, exist_ok=True)
        self.procs = {}

    def _dir(self, pid):
        if len(pid) != 12 or any(c not in "0123456789abcdef" for c in pid):
            raise ValueError("Invalid project ID")
        return ROOT / pid

    def _env(self, d, extra=None):
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(d),
            "PYTHONPATH": str(d / ".deps"),
            "PYTHONUNBUFFERED": "1",
        }
        f = d / ".env"
        if f.is_file():
            for line in f.read_text(errors="ignore").splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip().strip("\"'")
        if extra:
            env.update(extra)
        return env

    def upload(self, uid, pid, archive, name, main):
        d = self._dir(pid)
        d.mkdir(parents=True)
        with zipfile.ZipFile(archive) as z:
            z.extractall(d)
        (d / ".main").write_text(main)
        # write user env vars into .env if available
        try:
            from database import Database
            db = Database()
            envs = db.list_env_full(uid, pid)
            if envs:
                lines = [f"{k}={v}" for k, v in envs.items()]
                (d / ".env").write_text("\n".join(lines) + "\n")
        except Exception:
            pass

    def _pid(self, pid):
        f = self._dir(pid) / ".pid"
        try:
            n = int(f.read_text().strip())
            os.kill(n, 0)
            cmd = Path(f"/proc/{n}/cmdline").read_bytes().decode(errors="ignore")
            if str(self._dir(pid)) not in cmd:
                return None
            return n
        except (OSError, ValueError, FileNotFoundError):
            return None

    def status(self, uid, pid):
        p = self.procs.get(pid)
        if p is not None:
            code = p.poll()
            if code is None:
                return {"status": "running"}
            self.procs.pop(pid, None)
            return {"status": "finished" if code == 0 else "crashed"}
        return {"status": "running" if self._pid(pid) else "stopped"}

    def _kill(self, pid):
        p = self.procs.pop(pid, None)
        if p and p.poll() is None:
            try:
                p.terminate()
                p.wait(timeout=5)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        n = self._pid(pid)
        if n:
            try:
                os.kill(n, signal.SIGTERM)
            except OSError:
                pass
        f = self._dir(pid) / ".pid"
        f.unlink(missing_ok=True)

    def action(self, action, uid, pid):
        self._kill(pid)
        if action == "stop":
            return {"status": "stopped"}
        d = self._dir(pid)
        marker = d / ".main"
        if not marker.is_file():
            raise RuntimeError("Project files not found.")
        main = (d / marker.read_text().strip()).resolve()
        if not main.is_relative_to(d.resolve()) or not main.is_file():
            raise RuntimeError("Invalid startup file.")
        req = main.parent / "requirements.txt"
        script = (
            'if [ -f "$1" ]; then "$0" -m pip install -q --target .deps -r "$1" || exit 1; fi; '
            'exec "$0" -u "$2"'
        )
        from database import Database
        extra = Database().list_env_full(uid, pid)
        with open(d / ".log", "ab") as log:
            p = subprocess.Popen(
                ["sh", "-c", script, sys.executable, str(req) if req.is_file() else "", str(main)],
                cwd=str(d),
                env=self._env(d, extra),
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
        self.procs[pid] = p
        (d / ".pid").write_text(str(p.pid))
        return {"status": "running"}

    def logs(self, uid, pid):
        f = self._dir(pid) / ".log"
        if not f.is_file():
            return {"logs": ""}
        return {"logs": f.read_text(errors="ignore")[-8000:]}

    def delete(self, uid, pid):
        self._kill(pid)
        d = self._dir(pid)
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)

    def health(self):
        ROOT.mkdir(parents=True, exist_ok=True)
        return True
