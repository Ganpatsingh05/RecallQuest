import os
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    host = os.getenv("DB_HOST")
    password = quote(os.getenv("DB_PASSWORD", ""), safe="")
    DATABASE_URL = f"postgresql+psycopg://recallquest:{password}@{host}/recallquest" if host else "sqlite:///./recallquest.db"
DEMO_ENABLED = os.getenv("DEMO_ENABLED", "false").lower() == "true"
SESSION_SECURE = os.getenv("SESSION_SECURE", "false").lower() == "true"
COOKIE_NAME = "recallquest_session"
