import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv("DATA_DIR", BASE_DIR / "data"))
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "hosting.sqlite3"

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
OWNER_ID = int(os.getenv("OWNER_ID", "0"))
OWNER_USERNAME = os.getenv("OWNER_USERNAME", "OFFLINE_HACKER_FRANK")
SUPPORT_URL = os.getenv("SUPPORT_URL", "https://t.me/HACKER_FRANK")
CHANNEL_ID = os.getenv("CHANNEL_ID", "")  # optional: @channel or numeric ID
CHANNEL_URL = os.getenv("CHANNEL_URL", "")
MINI_APP_URL = os.getenv("MINI_APP_URL", "")
RUNNER_API_URL = os.getenv("RUNNER_API_URL", "").rstrip("/")
RUNNER_API_TOKEN = os.getenv("RUNNER_API_TOKEN", "")
WEB_HOST = "0.0.0.0"
PORT = int(os.getenv("PORT", "10000"))

# Telegram Bot API has a finite file-download limit; this is not unlimited.
MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "20"))
MAX_PROJECTS_PER_USER = int(os.getenv("MAX_PROJECTS_PER_USER", "5"))
MAX_ZIP_UNPACK_MB = int(os.getenv("MAX_ZIP_UNPACK_MB", "100"))
