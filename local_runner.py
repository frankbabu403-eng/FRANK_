"""Runs projects as subprocesses of this service. No VPS/Docker needed.
NOT a sandbox: only the owner may use it (see core.allowed)."""
import os, shutil, signal, subprocess, sys, zipfile
from config import DATA_DIR

ROOT = DATA_DIR / "projects"

class LocalRunner:
    def __init__(self):
        self.procs = {}

    def _env(self, d):
        # clean env so BOT_TOKEN of the panel is not handed to projects
        env = {"PATH": os.environ.get("PATH", ""), "HOME": str(d),
               "PYTHONPATH": str(d / ".deps"), "PYTHONUNBUFFERED": "1"}
        f = d / ".env"
        if f.is_file():
            for line in f.read_text(errors="ignore").splitlines():
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.split("=", 1)
                    env[k.strip()] = v.strip().strip("\"'")
        return env

    def upload(self, uid, pid, archive, name, main):
        d = ROOT / pid
        d.mkdir(parents=True)
        with zipfile.ZipFile(archive) as z:
            z.extractall(d)
        (d / ".main").write_text(main)

    def status(self, uid, pid):
        p = self.procs.get(pid)
        if p is None:
            return {"status": "stopped"}
        code = p.poll()
        if code is None:
            return {"status": "running"}
        return {"status": "finished" if code == 0 else "crashed"}

    def action(self, action, uid, pid):
        self._kill(pid)
        if action == "stop":
            return {"status": "stopped"}
        d = ROOT / pid
        if not (d / ".main").is_file():
            raise RuntimeError("Files नहीं मिलीं (restart पर मिट गईं)। दोबारा upload करें।")
        script = 'if [ -f "$1" ]; then "$0" -m pip install -q --target .deps -r "$1" || exit 1; fi; exec "$0" -u "$2"'
        main = d / (d / ".main").read_text()
        req = main.parent / "requirements.txt"
        with open(d / ".log", "wb") as log:
            self.procs[pid] = subprocess.Popen(
                ["sh", "-c", script, sys.executable, str(req), str(main)],
                cwd=main.parent, env=self._env(d), stdout=log, stderr=subprocess.STDOUT,
                start_new_session=True)
        return {"status": "running"}

    def _kill(self, pid):
        p = self.procs.pop(pid, None)
        if p and p.poll() is None:
            os.killpg(p.pid, signal.SIGTERM)
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)

    def logs(self, uid, pid):
        f = ROOT / pid / ".log"
        if not f.is_file():
            return {"logs": "अभी कोई log नहीं"}
        with open(f, "rb") as h:
            h.seek(max(0, f.stat().st_size - 3500))
            return {"logs": h.read().decode("utf-8", "replace") or "अभी कोई log नहीं"}

    def delete(self, uid, pid):
        self._kill(pid)
        shutil.rmtree(ROOT / pid, ignore_errors=True)

    def health(self):
        r = subprocess.run([sys.executable, "-c", "print('OK')"], capture_output=True, timeout=30)
        if r.stdout.strip() != b"OK":
            raise RuntimeError("Python process start नहीं हुआ")
