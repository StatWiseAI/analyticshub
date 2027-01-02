import os
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent


def _db_url():
    url = os.getenv("DATABASE_URL")
    if not url:
        return f"sqlite:///{BASE / 'instance' / 'analyticshub.db'}"
    # Render/Heroku style URLs -> SQLAlchemy + psycopg3 driver
    for old in ("postgres://", "postgresql://"):
        if url.startswith(old):
            return url.replace(old, "postgresql+psycopg://", 1)
    return url


class Config:
    ENV_NAME = os.getenv("APP_ENV", "development")
    IS_PROD = ENV_NAME == "production"
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
    SQLALCHEMY_DATABASE_URI = _db_url()
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    MAX_CONTENT_LENGTH = int(os.getenv("MAX_UPLOAD_MB", "25")) * 1024 * 1024
    MAX_ROWS = int(os.getenv("MAX_ROWS", "500000"))
    DATA_DIR = Path(os.getenv("DATA_DIR", BASE / "instance" / "datasets"))
    STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "file")  # "file" (disk) or "db" (stored in the database)
    ALLOWED_EXTENSIONS = {"csv", "xlsx", "xls", "tsv"}
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = IS_PROD
    REMEMBER_COOKIE_SECURE = IS_PROD
    REMEMBER_COOKIE_HTTPONLY = True
    WTF_CSRF_TIME_LIMIT = None
    SITE_ADMIN_EMAIL = os.getenv("SITE_ADMIN_EMAIL", "")
