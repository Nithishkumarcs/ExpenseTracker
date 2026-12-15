import os
from urllib.parse import quote_plus
from dotenv import load_dotenv

load_dotenv()


def build_database_uri() -> str:
    """Build SQLAlchemy database URI from environment variables."""
    explicit_url = os.getenv("DATABASE_URL")
    if explicit_url:
        return explicit_url

    engine = os.getenv("DB_ENGINE", "mysql").lower()
    if engine == "sqlite":
        db_path = os.getenv("SQLITE_PATH", "expense_tracker_dev.db")
        return f"sqlite:///{db_path}"

    host = os.getenv("DB_HOST", "localhost")
    port = os.getenv("DB_PORT", "3306")
    name = os.getenv("DB_NAME", "expense_tracker")
    user = os.getenv("DB_USER", "root")
    password = quote_plus(os.getenv("DB_PASSWORD", ""))
    return f"mysql+pymysql://{user}:{password}@{host}:{port}/{name}?charset=utf8mb4"


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev-secret-key-change-in-production")
    SQLALCHEMY_DATABASE_URI = build_database_uri()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # 16 MB upload limit
