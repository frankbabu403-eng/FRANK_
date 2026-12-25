"""Upload scan: env variables, requirements, bot type (Render-style auto detect)."""
import ast, re, sys
from pathlib import Path

SKIP = {".deps", "__MACOSX", ".git", "venv", ".venv", "__pycache__", "node_modules"}
PKG = {"telegram": "python-telegram-bot", "telebot": "pyTelegramBotAPI", "aiogram": "aiogram",
       "pyrogram": "pyrogram", "telethon": "telethon", "pytgcalls": "py-tgcalls", "yt_dlp": "yt-dlp",
       "PIL": "pillow", "dotenv": "python-dotenv", "bs4": "beautifulsoup4", "yaml": "pyyaml",
       "requests": "requests", "httpx": "httpx", "aiohttp": "aiohttp", "flask": "flask",
       "fastapi": "fastapi", "uvicorn": "uvicorn", "pymongo": "pymongo", "motor": "motor",
       "openai": "openai", "discord": "discord.py", "tgcrypto": "tgcrypto", "psutil": "psutil",
       "apscheduler": "apscheduler", "cv2": "opencv-python-headless", "numpy": "numpy",
       "pandas": "pandas", "qrcode": "qrcode", "gtts": "gTTS", "youtubesearchpython": "youtube-search-python",
       "youtube_search": "youtube-search", "Crypto": "pycryptodome", "redis": "redis", "aiofiles": "aiofiles",
       "pytz": "pytz", "lxml": "lxml", "matplotlib": "matplotlib", "groq": "groq", "nacl": "pynacl",
       "speedtest": "speedtest-cli", "pymysql": "pymysql", "sqlalchemy": "sqlalchemy"}
ENV = re.compile(r"""(?:getenv\(|environ\.get\(|environ\[)\s*["']([A-Z][A-Z0-9_]+)["']\s*(?:,\s*([^)\n]+))?""")


def files(d, pattern):
    for f in Path(d).rglob(pattern):
        if not SKIP & set(f.relative_to(d).parts) and f.is_file() and not f.is_symlink() and f.stat().st_size < 1_000_000:
            yield f


def read_env(path):
    out = {}
    for line in path.read_text(errors="ignore").splitlines():
        k, eq, v = line.strip().removeprefix("export ").partition("=")
        if eq and re.fullmatch(r"[A-Z][A-Z0-9_]*", k.strip()):
            out[k.strip()] = v.strip().strip("\"'")
    return out


ESSENTIAL = re.compile(r"(BOT_TOKEN|^TOKEN$|TELEGRAM_TOKEN|^API_ID$|^API_HASH$|SESSION|MONGO|DATABASE_URL|_API_KEY$|^API_KEY$|OWNER_ID)")


def needed_keys(tree):
    """Sirf wahi variables jinke bina code sach me nahi chalega."""
    need, optional = set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.BoolOp) and isinstance(n.op, ast.Or):
            for v in n.values[:-1]:  # getenv("X") or "default"
                optional |= {c.value for c in ast.walk(v) if isinstance(c, ast.Constant) and isinstance(c.value, str)}
    for n in ast.walk(tree):
        if (isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Load) and ast.unparse(n.value) in ("os.environ", "environ")
                and isinstance(n.slice, ast.Constant)):
            need.add(n.slice.value)
        elif isinstance(n, ast.Call) and n.args and isinstance(n.args[0], ast.Constant):
            if ast.unparse(n.func) in ("os.getenv", "getenv", "os.environ.get", "environ.get"):
                d = n.args[1] if len(n.args) > 1 else None
                empty = d is None or (isinstance(d, ast.Constant) and d.value in (None, "", "0", 0))
                key = n.args[0].value
                if empty and isinstance(key, str) and ESSENTIAL.search(key):
                    need.add(key)
    return {k for k in need if isinstance(k, str) and re.fullmatch(r"[A-Z][A-Z0-9_]*", k)} - optional


def scan(d):
    required, imports = set(), set()
    local = {p.stem for p in Path(d).rglob("*") if p.is_dir() or p.suffix == ".py"}
    for f in files(d, "*.py"):
        try:
            tree = ast.parse(f.read_text(errors="ignore"))
        except (SyntaxError, ValueError):
            continue
        required |= needed_keys(tree)
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                imports |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
                imports.add(n.module.split(".")[0])
    third = imports - set(sys.stdlib_module_names) - local
    kind = ("Music bot" if imports & {"pytgcalls", "yt_dlp"} else
            "Chat bot" if imports & {"openai", "google", "groq"} else
            "Telegram bot" if imports & {"telegram", "telebot", "aiogram", "pyrogram", "telethon"} else "Python app")
    return {"type": kind, "required": sorted(required - {"PATH", "HOME", "PORT"}),
            "packages": sorted({PKG[m] for m in third if m in PKG}),
            "unknown": sorted(m for m in third if m not in PKG)}


BAD_REQ = {"asyncio", "os", "sys", "logging", "json", "re", "time", "datetime", "sqlite3", "random"}


def clean_requirements(path):
    out = []
    for line in path.read_text(encoding="utf-8-sig", errors="ignore").replace("\x00", "").splitlines():
        line = line.strip()
        name = re.split(r"[<>=!~\[; ]", line)[0].lower()
        if not line or line.startswith("#") or name in BAD_REQ:
            continue
        out.append("python-telegram-bot" if name == "telegram" else line)
    path.write_text("\n".join(out) + "\n")


def prepare(content, main):
    """Startup folder me saaf requirements.txt rakho."""
    info = scan(content)
    base = (content / main).parent
    if main.endswith("/__main__.py"):
        base = base.parent
    target = base / "requirements.txt"
    if not target.is_file():
        found = sorted(files(content, "requirements.txt"), key=lambda p: len(p.parts))
        if found:
            target.write_bytes(found[0].read_bytes())
        elif info["packages"]:
            pk = info["packages"]
            if any("job_queue" in f.read_text(errors="ignore") for f in files(content, "*.py")):
                pk = ["python-telegram-bot[job-queue]" if p == "python-telegram-bot" else p for p in pk]
            target.write_text("\n".join(pk) + "\n")
            info["generated"] = True
    if target.is_file():
        clean_requirements(target)
    return info
