"""Online SQLite backup and restore utility (WAL-safe)."""

from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from backend.config import settings


def backup_sqlite(
    source_db: Path | None = None,
    backup_dir: Path | None = None,
) -> Path:
    """Create a hot, consistent backup of the SQLite database using sqlite3.backup()."""
    src = Path(source_db or settings.DATABASE_PATH).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Source database not found: {src}")

    dest_dir = Path(backup_dir or (_PROJECT_ROOT / "backups")).resolve()
    dest_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    dest = dest_dir / f"intrasocial_backup_{stamp}.db"

    src_conn = sqlite3.connect(str(src), timeout=15.0)
    dst_conn = sqlite3.connect(str(dest))
    try:
        src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    return dest


def restore_sqlite(
    backup_file: Path,
    target_db: Path | None = None,
) -> Path:
    """Restore a SQLite backup safely (takes a pre-restore snapshot if target exists)."""
    src = Path(backup_file).resolve()
    if not src.is_file():
        raise FileNotFoundError(f"Backup file not found: {src}")

    dst = Path(target_db or settings.DATABASE_PATH).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)

    if dst.is_file():
        backup_sqlite(source_db=dst, backup_dir=dst.parent / "pre_restore_snapshots")

    src_conn = sqlite3.connect(str(src))
    dst_conn = sqlite3.connect(str(dst), timeout=15.0)
    try:
        src_conn.backup(dst_conn)
        dst_conn.execute("PRAGMA journal_mode = WAL;")
        dst_conn.commit()
    finally:
        dst_conn.close()
        src_conn.close()

    return dst


def main() -> None:
    parser = argparse.ArgumentParser(description="IntraSocial SQLite Backup & Restore")
    parser.add_argument("--source", type=Path, default=None, help="Path to active SQLite DB")
    parser.add_argument("--output-dir", type=Path, default=None, help="Directory for backup files")
    parser.add_argument("--restore", type=Path, default=None, help="Backup file path to restore")
    args = parser.parse_args()

    if args.restore is not None:
        restored = restore_sqlite(args.restore, target_db=args.source)
        print(f"Database restored safely to: {restored}")
    else:
        created = backup_sqlite(source_db=args.source, backup_dir=args.output_dir)
        print(f"Backup created successfully: {created}")


if __name__ == "__main__":
    main()

