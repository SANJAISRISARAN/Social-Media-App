"""Deployment readiness tests: backup/restore, PostgreSQL export prep, Docker/Caddy config."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from backend.auth import hash_password
from backend.database import get_async_db
from backend.models import utc_now_iso
from scripts.backup_db import backup_sqlite, restore_sqlite
from scripts.migrate_sqlite_to_postgres import export_sqlite_snapshot

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.asyncio
async def test_sqlite_backup_restore_and_readonly_pg_export(isolated_env, tmp_path):
    db_path = isolated_env

    # Seed user + post + message
    async with get_async_db(db_path) as db:
        u_cur = await db.execute(
            "INSERT INTO users (username, email, password_hash, bio, role, is_active, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("deploy_user", "deploy@example.com", hash_password("secret123"), "Deploy", "admin", 1, utc_now_iso()),
        )
        uid = u_cur.lastrowid
        await db.execute(
            "INSERT INTO posts (user_id, content, image_path, created_at) VALUES (?, ?, ?, ?)",
            (uid, "Backup persistence check", "", utc_now_iso()),
        )
        await db.commit()

    # 1. Hot SQLite backup
    backup_file = backup_sqlite(source_db=db_path, backup_dir=tmp_path / "backups")
    assert backup_file.is_file()

    # 2. Read-only export for PostgreSQL migration does NOT delete or alter SQLite DB
    mtime_before = db_path.stat().st_mtime_ns
    snapshot = export_sqlite_snapshot(db_path)
    assert len(snapshot["users"]) == 1
    assert len(snapshot["posts"]) == 1
    assert db_path.exists()
    assert db_path.stat().st_mtime_ns == mtime_before

    # 3. Verify restore works into a separate target DB
    restored_target = tmp_path / "restored.db"
    restore_sqlite(backup_file=backup_file, target_db=restored_target)
    restored_snap = export_sqlite_snapshot(restored_target)
    assert len(restored_snap["users"]) == 1
    assert restored_snap["posts"][0]["content"] == "Backup persistence check"


def test_docker_compose_caddy_and_pg_schema_structure():
    compose_path = PROJECT_ROOT / "docker-compose.yml"
    caddy_path = PROJECT_ROOT / "Caddyfile"
    pg_schema_path = PROJECT_ROOT / "scripts" / "postgres_schema.sql"

    assert (PROJECT_ROOT / "Dockerfile.backend").is_file()
    assert (PROJECT_ROOT / "Dockerfile.frontend").is_file()
    assert (PROJECT_ROOT / ".dockerignore").is_file()
    assert (PROJECT_ROOT / ".env.prod.example").is_file()
    assert caddy_path.is_file()
    assert pg_schema_path.is_file()

    compose = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
    services = compose["services"]

    # Backend is internal only (expose, no public ports) and uses persistent volumes
    assert "ports" not in services["backend"]
    assert "8000" in services["backend"]["expose"]
    assert "db_data:/app/data" in services["backend"]["volumes"]
    assert "uploads_data:/app/uploads" in services["backend"]["volumes"]

    # Frontend talks to backend via internal Docker service name, not localhost
    fe_api_url = services["frontend"]["environment"]["API_BASE_URL"]
    assert fe_api_url == "http://backend:8000"
    assert "localhost" not in fe_api_url and "127.0.0.1" not in fe_api_url

    # Caddy exposes 80 and 443 and proxies to frontend:8501
    assert "80:80" in services["caddy"]["ports"]
    assert "443:443" in services["caddy"]["ports"]
    caddy_text = caddy_path.read_text(encoding="utf-8")
    assert "reverse_proxy frontend:8501" in caddy_text

    # PostgreSQL schema includes all 6 IntraSocial tables
    pg_sql = pg_schema_path.read_text(encoding="utf-8")
    for table in ("users", "posts", "comments", "likes", "messages", "revoked_tokens"):
        assert f"CREATE TABLE IF NOT EXISTS {table}" in pg_sql

