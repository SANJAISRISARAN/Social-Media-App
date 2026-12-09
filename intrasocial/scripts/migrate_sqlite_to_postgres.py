"""Non-destructive SQLite -> PostgreSQL migration utility for IntraSocial.

Reads from the existing SQLite database in strict read-only URI mode (never deletes or modifies it)
and migrates all tables, relationships, and identity sequences to a target PostgreSQL database.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_SCHEMA_SQL_PATH = Path(__file__).resolve().parent / "postgres_schema.sql"

TABLE_ORDER = ("users", "posts", "comments", "likes", "messages", "revoked_tokens")
IDENTITY_TABLES = (
    ("users", "user_id"),
    ("posts", "post_id"),
    ("comments", "comment_id"),
    ("likes", "like_id"),
    ("messages", "message_id"),
)


def export_sqlite_snapshot(sqlite_path: Path) -> dict[str, list[dict[str, Any]]]:
    """Read all IntraSocial tables from SQLite in strict read-only mode."""
    resolved = Path(sqlite_path).resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"SQLite database not found: {resolved}")

    uri = f"file:{resolved.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=15.0)
    conn.row_factory = sqlite3.Row
    snapshot: dict[str, list[dict[str, Any]]] = {}
    try:
        for table in TABLE_ORDER:
            rows = conn.execute(f"SELECT * FROM {table}").fetchall()
            snapshot[table] = [dict(r) for r in rows]
    finally:
        conn.close()
    return snapshot


def migrate_to_postgres(sqlite_path: Path, pg_dsn: str) -> dict[str, int]:
    """Migrate data from SQLite to PostgreSQL without modifying the SQLite source."""
    try:
        import psycopg  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "psycopg is required for live PostgreSQL migration. "
            "Install it with: pip install 'psycopg[binary]>=3.2.0'"
        ) from exc

    snapshot = export_sqlite_snapshot(sqlite_path)
    ddl = _SCHEMA_SQL_PATH.read_text(encoding="utf-8")
    migrated_counts: dict[str, int] = {}

    with psycopg.connect(pg_dsn) as pg_conn:
        with pg_conn.cursor() as cur:
            cur.execute(ddl)

            for row in snapshot["users"]:
                cur.execute(
                    """
                    INSERT INTO users (user_id, username, email, password_hash, profile_picture, bio, role, is_active, created_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (user_id) DO NOTHING
                    """,
                    (
                        row["user_id"],
                        row["username"],
                        row["email"],
                        row["password_hash"],
                        row["profile_picture"],
                        row["bio"],
                        row["role"],
                        bool(row["is_active"]),
                        row["created_at"],
                    ),
                )

            for row in snapshot["posts"]:
                cur.execute(
                    """
                    INSERT INTO posts (post_id, user_id, content, image_path, created_at, updated_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (post_id) DO NOTHING
                    """,
                    (
                        row["post_id"],
                        row["user_id"],
                        row["content"],
                        row["image_path"],
                        row["created_at"],
                        row["updated_at"],
                    ),
                )

            for row in snapshot["comments"]:
                cur.execute(
                    """
                    INSERT INTO comments (comment_id, post_id, user_id, content, created_at)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (comment_id) DO NOTHING
                    """,
                    (
                        row["comment_id"],
                        row["post_id"],
                        row["user_id"],
                        row["content"],
                        row["created_at"],
                    ),
                )

            for row in snapshot["likes"]:
                cur.execute(
                    """
                    INSERT INTO likes (like_id, post_id, user_id, created_at)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (like_id) DO NOTHING
                    """,
                    (row["like_id"], row["post_id"], row["user_id"], row["created_at"]),
                )

            for row in snapshot["messages"]:
                cur.execute(
                    """
                    INSERT INTO messages (message_id, sender_id, receiver_id, content, timestamp, is_read)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (message_id) DO NOTHING
                    """,
                    (
                        row["message_id"],
                        row["sender_id"],
                        row["receiver_id"],
                        row["content"],
                        row["timestamp"],
                        bool(row["is_read"]),
                    ),
                )

            for row in snapshot["revoked_tokens"]:
                cur.execute(
                    """
                    INSERT INTO revoked_tokens (jti, expires_at)
                    VALUES (%s, %s)
                    ON CONFLICT (jti) DO NOTHING
                    """,
                    (row["jti"], row["expires_at"]),
                )

            for table, pk_col in IDENTITY_TABLES:
                cur.execute(
                    f"""
                    SELECT setval(
                        pg_get_serial_sequence('{table}', '{pk_col}'),
                        COALESCE((SELECT MAX({pk_col}) FROM {table}), 1),
                        (SELECT COUNT(*) > 0 FROM {table})
                    )
                    """
                )
                cur.execute(f"SELECT COUNT(*) FROM {table}")
                migrated_counts[table] = int(cur.fetchone()[0])

        pg_conn.commit()

    return migrated_counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Non-destructive SQLite -> PostgreSQL migration")
    parser.add_argument(
        "--sqlite-path",
        type=Path,
        default=_PROJECT_ROOT / "intrasocial.db",
        help="Path to existing SQLite DB (read-only)",
    )
    parser.add_argument(
        "--pg-dsn",
        type=str,
        default=None,
        help="Target PostgreSQL DSN, e.g. postgresql://user:pass@localhost:5432/intrasocial",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Inspect SQLite row counts without writing to PostgreSQL",
    )
    args = parser.parse_args()

    snapshot = export_sqlite_snapshot(args.sqlite_path)
    print("SQLite snapshot (read-only):", {k: len(v) for k, v in snapshot.items()})

    if args.dry_run:
        print("Dry-run complete. SQLite database was not modified.")
        return

    if not args.pg_dsn:
        print("Error: --pg-dsn is required unless --dry-run is specified.", file=sys.stderr)
        sys.exit(2)

    counts = migrate_to_postgres(args.sqlite_path, args.pg_dsn)
    print("PostgreSQL migration completed cleanly. Target counts:", counts)


if __name__ == "__main__":
    main()

