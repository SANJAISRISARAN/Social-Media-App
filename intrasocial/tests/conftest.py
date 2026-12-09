"""Pytest fixtures for isolated SQLite DB and FastAPI ASGI test client."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

# Ensure `intrasocial/` is on sys.path
_TESTS_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _TESTS_DIR.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from backend.auth import clear_revoked_tokens
from backend.config import settings
from backend.database import async_init_db
from backend.main import app


@pytest_asyncio.fixture()
async def isolated_env(tmp_path: Path):
    """Provide a fresh SQLite DB and upload directory for every test."""
    orig_db = settings.DATABASE_PATH
    orig_upload = settings.UPLOAD_DIR
    orig_prof = settings.PROFILE_UPLOAD_DIR
    orig_post = settings.POST_UPLOAD_DIR

    db_file = tmp_path / "test_intrasocial.db"
    upload_dir = tmp_path / "uploads"
    settings.DATABASE_PATH = db_file
    settings.UPLOAD_DIR = upload_dir
    settings.PROFILE_UPLOAD_DIR = upload_dir / "profiles"
    settings.POST_UPLOAD_DIR = upload_dir / "posts"
    settings.ensure_directories()

    clear_revoked_tokens()
    await async_init_db(db_file)

    yield db_file

    clear_revoked_tokens()
    settings.DATABASE_PATH = orig_db
    settings.UPLOAD_DIR = orig_upload
    settings.PROFILE_UPLOAD_DIR = orig_prof
    settings.POST_UPLOAD_DIR = orig_post


@pytest_asyncio.fixture()
async def client(isolated_env):
    """Async HTTPX client mounted directly against the FastAPI ASGI app."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
