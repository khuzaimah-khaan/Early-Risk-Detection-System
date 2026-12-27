"""Settings, read from environment variables (or Backend_V2/.env).  No secret has a default."""
import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_DIR / ".env")


def database_url() -> str:
    url = os.getenv("DATABASE_URL")
    if not url:
        raise ValueError("DATABASE_URL is not set. Copy Backend_V2/.env.example to Backend_V2/.env.")
    # SQLAlchemy 2.1 maps a bare postgresql:// to psycopg 3; this project installs psycopg2.
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg2://" + url[len("postgresql://"):]
    return url


def upload_dir() -> Path:
    path = Path(os.getenv("UPLOAD_DIR") or BACKEND_DIR / "uploads")
    path.mkdir(parents=True, exist_ok=True)
    return path


def max_upload_bytes() -> int:
    return int(float(os.getenv("MAX_UPLOAD_MB", "15")) * 1024 * 1024)


def cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    return [o.strip() for o in raw.split(",") if o.strip()]


def gemini_api_key() -> str | None:
    return os.getenv("GEMINI_API_KEY") or None


def gemini_model() -> str:
    return os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")      # same default as the prototype scripts
def jira_email() -> str | None:
    return os.getenv("JIRA_EMAIL") or None


def jira_api_token() -> str | None:
    return os.getenv("JIRA_API_TOKEN") or None
