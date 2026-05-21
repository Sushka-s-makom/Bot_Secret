import os
import socks
from pathlib import Path
from urllib.parse import urlparse
from dotenv import load_dotenv

load_dotenv()

MASTER_BOT_TOKEN: str = os.environ["MASTER_BOT_TOKEN"]
API_ID: int = int(os.environ["API_ID"])
API_HASH: str = os.environ["API_HASH"]

DB_PATH: str = os.environ.get("DB_PATH", "audit.db")
SESSIONS_DIR: Path = Path(os.environ.get("SESSIONS_DIR", "sessions"))
MEDIA_DIR: Path = Path(os.environ.get("MEDIA_DIR", "media"))
TTL_HOURS: int = int(os.environ.get("TTL_HOURS", "48"))
CLEANUP_INTERVAL_HOURS: int = int(os.environ.get("CLEANUP_INTERVAL_HOURS", "2"))

SESSIONS_DIR.mkdir(exist_ok=True)
MEDIA_DIR.mkdir(exist_ok=True)

# Optional proxy: socks5://user:pass@host:port  or  http://host:port
PROXY_URL: str | None = os.environ.get("PROXY_URL") or None

# GitHub repo URL shown in /full_privacy (optional)
GITHUB_REPO_URL: str = os.environ.get("GITHUB_REPO_URL", "")
