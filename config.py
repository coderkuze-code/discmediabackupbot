
import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN")
PREFIX = os.getenv("PREFIX", "!")

BACKUP_DIR = BASE_DIR / os.getenv("BACKUP_DIR", "backups")
MEDIA_DIR = BASE_DIR / os.getenv("MEDIA_DIR", "media")

DATABASE_PATH = BASE_DIR / os.getenv(
    "DATABASE_PATH",
    "backups/eclipse_backup.db"
)

BACKUP_BATCH_SIZE = int(os.getenv("BACKUP_BATCH_SIZE", "100"))
MAX_CONCURRENT_DOWNLOADS = int(
    os.getenv("MAX_CONCURRENT_DOWNLOADS", "5")
)

MAX_RETRIES = 5
RETRY_DELAY = 2

def initialize_directories():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)

def validate_config():
    if not DISCORD_TOKEN:
        raise ValueError("DISCORD_TOKEN is missing from .env")

    if BACKUP_BATCH_SIZE < 1:
        raise ValueError("BACKUP_BATCH_SIZE must be positive")

    if MAX_CONCURRENT_DOWNLOADS < 1:
        raise ValueError("MAX_CONCURRENT_DOWNLOADS must be positive")

initialize_directories()
