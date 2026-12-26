"""Flask 應用程式設定（支援本機 SQLite 與 Vercel PostgreSQL 無縫切換）."""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _normalize_database_url(raw_url: str) -> str:
    url = raw_url.strip()
    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql://", 1)
    return url


class Config:
    IS_VERCEL = bool(os.environ.get("VERCEL"))

    SECRET_KEY = os.environ.get("SECRET_KEY", "").strip() or "dev-only-change-secret-key"
    USING_DEFAULT_SECRET_KEY = not bool(os.environ.get("SECRET_KEY", "").strip())

    ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "").strip() or "arashi-admin"
    USING_DEFAULT_ADMIN_PASSWORD = not bool(os.environ.get("ADMIN_PASSWORD", "").strip())

    PRINT_AGENT_TOKEN = os.environ.get("PRINT_AGENT_TOKEN", "").strip() or "dev-print-token"
    USING_DEFAULT_PRINT_TOKEN = not bool(os.environ.get("PRINT_AGENT_TOKEN", "").strip())

    _raw_db_url = os.environ.get("DATABASE_URL", "").strip()
    if _raw_db_url:
        SQLALCHEMY_DATABASE_URI = _normalize_database_url(_raw_db_url)
        USING_EPHEMERAL_DB = False
    elif IS_VERCEL:
        # Vercel 尚未設定 DATABASE_URL 時避免啟動直接 500；後台會顯示醒目警告
        SQLALCHEMY_DATABASE_URI = "sqlite:////tmp/arashi.db"
        USING_EPHEMERAL_DB = True
    else:
        _instance_dir = BASE_DIR / "instance"
        _instance_dir.mkdir(parents=True, exist_ok=True)
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{(_instance_dir / 'arashi.db').as_posix()}"
        USING_EPHEMERAL_DB = False

    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = (
        {"pool_pre_ping": True, "pool_recycle": 300}
        if SQLALCHEMY_DATABASE_URI.startswith("postgresql://")
        else {}
    )

    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    SESSION_COOKIE_SECURE = IS_VERCEL

    # 餐廳基本資訊（可由環境變數覆蓋，未來接真實店家資訊無須改程式碼）
    RESTAURANT_NAME = os.environ.get("RESTAURANT_NAME", "嵐屋拉麵")
    RESTAURANT_SUBTITLE = os.environ.get("RESTAURANT_SUBTITLE", "ARASHI RAMEN")
    RESTAURANT_ADDRESS = os.environ.get("RESTAURANT_ADDRESS", "台北市大安區仁愛路四段 88 號")
    RESTAURANT_PHONE = os.environ.get("RESTAURANT_PHONE", "02-2700-1234")
    RESTAURANT_HOURS = os.environ.get("RESTAURANT_HOURS", "11:30–14:30 / 17:30–22:00（週二公休）")
    PUBLIC_BASE_URL = os.environ.get("PUBLIC_BASE_URL", "").strip().rstrip("/")
    APP_TIMEZONE = os.environ.get("APP_TIMEZONE", "Asia/Taipei")
