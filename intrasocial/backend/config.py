"""Central configuration for IntraSocial."""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

# Base directory is `intrasocial/`
BASE_DIR: Path = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _resolve_path(env_val: str, default_rel: str) -> Path:
    raw = os.getenv(env_val, default_rel)
    p = Path(raw)
    if not p.is_absolute():
        p = (BASE_DIR / p).resolve()
    return p


class Settings:
    """Application settings loaded from environment variables."""

    APP_NAME: str = os.getenv("APP_NAME", "IntraSocial")
    ENVIRONMENT: str = os.getenv("ENVIRONMENT", "development")

    SECRET_KEY: str = os.getenv(
        "SECRET_KEY",
        "intrasocial-dev-secret-key-change-me-in-production-32bytes",
    )
    ALGORITHM: str = os.getenv("ALGORITHM", "HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(
        os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440")
    )

    DATABASE_PATH: Path = _resolve_path("DATABASE_PATH", "intrasocial.db")
    UPLOAD_DIR: Path = _resolve_path("UPLOAD_DIR", "uploads")
    PROFILE_UPLOAD_DIR: Path = UPLOAD_DIR / "profiles"
    POST_UPLOAD_DIR: Path = UPLOAD_DIR / "posts"

    MAX_UPLOAD_SIZE_MB: int = int(os.getenv("MAX_UPLOAD_SIZE_MB", "5"))
    MAX_UPLOAD_SIZE_BYTES: int = MAX_UPLOAD_SIZE_MB * 1024 * 1024
    ALLOWED_IMAGE_EXTENSIONS: frozenset[str] = frozenset(
        {".jpg", ".jpeg", ".png", ".gif", ".webp"}
    )

    BACKEND_HOST: str = os.getenv("BACKEND_HOST", "0.0.0.0")
    BACKEND_PORT: int = int(os.getenv("BACKEND_PORT", "8000"))
    FRONTEND_HOST: str = os.getenv("FRONTEND_HOST", "0.0.0.0")
    FRONTEND_PORT: int = int(os.getenv("FRONTEND_PORT", "8501"))
    API_BASE_URL: str = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    CORS_ORIGINS: list[str] = [
        origin.strip()
        for origin in os.getenv("CORS_ORIGINS", "*").split(",")
        if origin.strip()
    ] or ["*"]

    @classmethod
    def ensure_directories(cls) -> None:
        """Create required directories if they do not exist."""
        cls.DATABASE_PATH.parent.mkdir(parents=True, exist_ok=True)
        cls.PROFILE_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        cls.POST_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_directories()
