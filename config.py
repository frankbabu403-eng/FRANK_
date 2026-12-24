import os
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
_env = BASE_DIR / ".env"
if _env.is_file():  # plain "python service.py" also reads .env
    for _l in _env.read_text().splitlines():
        _k, _eq, _v = _l.strip().partition("=")
        if _eq and not _k.startswith("#") and _v:
            os.environ.setdefault(_k.strip(), _v.strip().strip("\"'"))
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data"))).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)

os.umask(0o077)
PUBLIC_HOSTING = os.getenv("PUBLIC_HOSTING", "1") == "1"
DB_PATH = DATA_DIR / "hosting.sqlite3"
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "7708956278"))
OWNER_USERNAME = os.getenv("OWNER_USERNAME", "").lstrip("@")
SUPPORT_URL = os.getenv("SUPPORT_URL", "https://t.me/HACKER_FRANK")
CHANNEL_ID = os.getenv("CHANNEL_ID", "").strip()
CHANNEL_URL = os.getenv("CHANNEL_URL", "").strip()
LOGGER_CHANNEL_ID = os.getenv("LOGGER_CHANNEL_ID", "").strip()

MINI_APP_URL = (
    os.getenv("RENDER_EXTERNAL_URL")
    or os.getenv("MINI_APP_URL")
    or os.getenv("RAILWAY_PUBLIC_DOMAIN")
    or ""
).strip()
MINI_APP_URL = MINI_APP_URL.rstrip("/")
if MINI_APP_URL and "://" not in MINI_APP_URL:
    MINI_APP_URL = "https://" + MINI_APP_URL
# Telegram opens Mini Apps only on HTTPS with a domain, never http:// or a bare IP
if not MINI_APP_URL.startswith("https://") or re.match(r"https://[\d.]+(:\d+)?$", MINI_APP_URL):
    MINI_APP_URL = ""

RUNNER_MODE = os.getenv("RUNNER_MODE", "local").strip().lower()
RUNNER_API_URL = os.getenv("RUNNER_API_URL", "").rstrip("/")
RUNNER_API_TOKEN = os.getenv("RUNNER_API_TOKEN", "")

PORT = int(os.getenv("PORT", "10000"))
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "20"))
MAX_ZIP_UNPACK_MB = int(os.getenv("MAX_ZIP_UNPACK_MB", "100"))
MAX_BROADCAST_PER_SECOND = float(os.getenv("MAX_BROADCAST_PER_SECOND", "20"))

# Plan limits
FREE_MAX_PROJECTS = int(os.getenv("FREE_MAX_PROJECTS", "2"))
PREMIUM_MAX_PROJECTS = int(os.getenv("PREMIUM_MAX_PROJECTS", "10"))
FREE_MAX_UPLOAD_MB = int(os.getenv("FREE_MAX_UPLOAD_MB", "15"))
PREMIUM_MAX_UPLOAD_MB = int(os.getenv("PREMIUM_MAX_UPLOAD_MB", "50"))

# Secret key for encrypting env vars at rest
SECRET_KEY = os.getenv("SECRET_KEY", "")
if not SECRET_KEY:
    _sk = DATA_DIR / ".secret_key"
    if _sk.is_file():
        SECRET_KEY = _sk.read_text().strip()
    else:
        import secrets as _secrets
        SECRET_KEY = _secrets.token_hex(32)
        _sk.write_text(SECRET_KEY)
        os.chmod(_sk, 0o600)
FIREBASE_URL = os.getenv("FIREBASE_URL", "").rstrip("/")
FIREBASE_SECRET = os.getenv("FIREBASE_SECRET", "")
RUNNER_DATA = Path(os.getenv("RUNNER_DATA", str(BASE_DIR / "runner-data"))).resolve()

PLAN_FREE = "free"
PLAN_PREMIUM = "premium"
