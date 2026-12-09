"""Optional development-only script to create sample test users in SQLite."""

from __future__ import annotations

import sys
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from backend.auth import hash_password
from backend.database import get_db_connection, init_db
from backend.models import utc_now_iso


DEV_USERS = [
    ("admin", "admin@intrasocial.local", "admin123", "IntraSocial LAN Administrator", "admin"),
    ("alice", "alice@intrasocial.local", "alice123", "Frontend & UI Enthusiast", "user"),
    ("bob", "bob@intrasocial.local", "bob12345", "Backend & AsyncIO Engineer", "moderator"),
]


def seed_users() -> None:
    init_db()
    with get_db_connection() as conn:
        for username, email, password, bio, role in DEV_USERS:
            existing = conn.execute(
                "SELECT user_id FROM users WHERE username = ? OR email = ?",
                (username, email),
            ).fetchone()
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO users (username, email, password_hash, profile_picture, bio, role, is_active, created_at)
                    VALUES (?, ?, ?, '', ?, ?, 1, ?)
                    """,
                    (username, email, hash_password(password), bio, role, utc_now_iso()),
                )
                print(f"Created dev user: {username} (role={role})")
            else:
                print(f"Skipped existing user: {username}")
        conn.commit()


if __name__ == "__main__":
    seed_users()
