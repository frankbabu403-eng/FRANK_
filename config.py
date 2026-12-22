import os
from pathlib import Path

DATA_DIR = Path(os.getenv("DATA_DIR") or Path(__file__).resolve().parent / "data").resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "hosting.sqlite3"

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()          # only required setting
OWNER_ID = int(os.getenv("OWNER_ID") or 7708956278)
OWNER_USERNAME = os.getenv("OWNER_USERNAME", "OFFLINE_HACKER_FRANK")
SUPPORT_URL = os.getenv("SUPPORT_URL", "https://t.me/HACKER_FRANK")
CHANNEL_ID = os.getenv("CHANNEL_ID", "")
CHANNEL_URL = os.getenv("CHANNEL_URL", "")
# Render sets RENDER_EXTERNAL_URL automatically
MINI_APP_URL = os.getenv("MINI_APP_URL") or os.getenv("RENDER_EXTERNAL_URL", "")
if not MINI_APP_URL and os.getenv("RAILWAY_PUBLIC_DOMAIN"):
    MINI_APP_URL = "https://" + os.environ["RAILWAY_PUBLIC_DOMAIN"]
if not MINI_APP_URL.startswith("https://"):
    MINI_APP_URL = ""  # Telegram accepts only HTTPS
LOGGER_CHANNEL_ID = os.getenv("LOGGER_CHANNEL_ID", "").strip()
RUNNER_MODE = os.getenv("RUNNER_MODE", "local")         # local | remote
RUNNER_API_URL = os.getenv("RUNNER_API_URL", "").rstrip("/")
RUNNER_API_TOKEN = os.getenv("RUNNER_API_TOKEN", "")
PORT = int(os.getenv("PORT", "10000"))
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "20"))
MAX_PROJECTS_PER_USER = int(os.getenv("MAX_PROJECTS_PER_USER", "2"))
MAX_ZIP_UNPACK_MB = int(os.getenv("MAX_ZIP_UNPACK_MB", "100"))
