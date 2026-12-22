import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DATA_DIR", str(BASE_DIR / "data"))).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = DATA_DIR / "hosting.sqlite3"
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
OWNER_ID = int(os.getenv("OWNER_ID", "7708956278"))
OWNER_USERNAME = os.getenv("OWNER_USERNAME", "OFFLINE_HACKER_FRANK").lstrip("@")
SUPPORT_URL = os.getenv("SUPPORT_URL", "https://t.me/HACKER_FRANK")
CHANNEL_ID = os.getenv("CHANNEL_ID", "").strip()
CHANNEL_URL = os.getenv("CHANNEL_URL", "").strip()
LOGGER_CHANNEL_ID = os.getenv("LOGGER_CHANNEL_ID", "").strip()

MINI_APP_URL = (
    os.getenv("MINI_APP_URL")
    or os.getenv("RENDER_EXTERNAL_URL")
    or os.getenv("RAILWAY_PUBLIC_DOMAIN")
    or ""
).strip()
if MINI_APP_URL and not MINI_APP_URL.startswith(("http://", "https://")):
    MINI_APP_URL = "https://" + MINI_APP_URL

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
SECRET_KEY = os.getenv("SECRET_KEY", "frank-hosting-change-this-secret-key-32b")

PLAN_FREE = "free"
PLAN_PREMIUM = "premium"

FIREBASE_URL = os.getenv("FIREBASE_URL", "https://toxice-aaruchatbot-default-rtdb.firebaseio.com").strip().rstrip("/")
FIREBASE_SECRET = os.getenv("FIREBASE_SECRET", "").strip()
WELCOME_VIDEO_URL = os.getenv("WELCOME_VIDEO_URL", "").strip()
