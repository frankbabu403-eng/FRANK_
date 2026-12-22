import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = Path(os.getenv('DATA_DIR', str(BASE_DIR / 'data'))).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / 'hosting.sqlite3'
BOT_TOKEN = os.getenv('BOT_TOKEN', '').strip()
OWNER_ID = int(os.getenv('OWNER_ID', '7708956278'))
OWNER_USERNAME = os.getenv('OWNER_USERNAME', 'OFFLINE_HACKER_FRANK').lstrip('@')
SUPPORT_URL = os.getenv('SUPPORT_URL', 'https://t.me/HACKER_FRANK')
CHANNEL_ID = os.getenv('CHANNEL_ID', '').strip()
CHANNEL_URL = os.getenv('CHANNEL_URL', '').strip()
LOGGER_CHANNEL_ID = os.getenv('LOGGER_CHANNEL_ID', '').strip()
def _url(v):
    v=(v or '').strip()
    if not v: return ''
    host=v.split('://',1)[-1].split('/',1)[0]
    return 'https://'+host
URL_CANDIDATES=[u for u in (_url(os.getenv(k)) for k in ('MINI_APP_URL','RENDER_EXTERNAL_URL','RAILWAY_PUBLIC_DOMAIN')) if u]
MINI_APP_URL=URL_CANDIDATES[0] if URL_CANDIDATES else ''
WELCOME_VIDEO_URL=os.getenv('WELCOME_VIDEO_URL','').strip()
RUNNER_MODE = os.getenv('RUNNER_MODE', 'local').strip().lower()
RUNNER_API_URL = os.getenv('RUNNER_API_URL', '').rstrip('/')
RUNNER_API_TOKEN = os.getenv('RUNNER_API_TOKEN', '')
PORT = int(os.getenv('PORT', '10000'))
MAX_UPLOAD_MB = int(os.getenv('MAX_UPLOAD_MB', '20'))
MAX_PROJECTS_PER_USER = int(os.getenv('MAX_PROJECTS_PER_USER', '2'))
MAX_ZIP_UNPACK_MB = int(os.getenv('MAX_ZIP_UNPACK_MB', '100'))
MAX_BROADCAST_PER_SECOND = float(os.getenv('MAX_BROADCAST_PER_SECOND', '20'))
