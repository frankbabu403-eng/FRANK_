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
       "apscheduler": "apscheduler", "cv2": "opencv-python-headless", "numpy": "numpy"}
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


def scan(d):
    required, imports = set(), set()
    local = {p.stem for p in Path(d).rglob("*") if p.is_dir() or p.suffix == ".py"}
    for f in files(d, "*.py"):
        text = f.read_text(errors="ignore")
        for key, default in ENV.findall(text):
            if default.strip() in ("", "None", '""', "''", "0", '"0"', "'0'"):
                required.add(key)
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            continue
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                imports |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
                imports.add(n.module.split(".")[0])
    for name in (".env.example", ".env.sample", "sample.env"):
        for f in files(d, name):
            required |= {k for k, v in read_env(f).items() if not v}
    third = imports - set(sys.stdlib_module_names) - local
    kind = ("Music bot" if imports & {"pytgcalls", "yt_dlp"} else
            "Chat bot" if imports & {"openai", "google", "groq"} else
            "Telegram bot" if imports & {"telegram", "telebot", "aiogram", "pyrogram", "telethon"} else "Python app")
    return {"type": kind, "required": sorted(required - {"PATH", "HOME", "PORT"}),
            "packages": sorted({PKG[m] for m in third if m in PKG}),
            "unknown": sorted(m for m in third if m not in PKG)}


def prepare(content, main):
    """Make sure requirements.txt sits next to the startup file."""
    info = scan(content)
    target = (content / main).parent / "requirements.txt"
    if not target.is_file():
        found = sorted(files(content, "requirements.txt"), key=lambda p: len(p.parts))
        if found:
            target.write_bytes(found[0].read_bytes())
        elif info["packages"]:
            target.write_text("\n".join(info["packages"]) + "\n")
            info["generated"] = True
    return info
