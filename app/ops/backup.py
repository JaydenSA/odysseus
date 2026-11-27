"""Safe SQLite backup and restore utilities for ODYSSEUS."""
from __future__ import annotations
import argparse
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[2]
DB_PATH = Path(os.getenv("ODYSSEUS_DATABASE_PATH", str(ROOT / "odysseus.db"))).expanduser()
BACKUP_DIR = Path(os.getenv("ODYSSEUS_BACKUP_DIR", str(ROOT / "backups"))).expanduser()

def backup_database(destination: str | None = None) -> Path:
    if not DB_PATH.is_file():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = Path(destination).expanduser() if destination else BACKUP_DIR / f"odysseus-{stamp}.db"
    target.parent.mkdir(parents=True, exist_ok=True)
    source = sqlite3.connect(str(DB_PATH))
    dest = sqlite3.connect(str(target))
    try:
        source.backup(dest)
        result = dest.execute("PRAGMA integrity_check").fetchone()
        if not result or result[0] != "ok":
            raise RuntimeError(f"Backup integrity check failed: {result}")
    finally:
        dest.close()
        source.close()
    return target

def restore_database(source_path: str) -> Path:
    source_path = Path(source_path).expanduser().resolve(strict=True)
    if not source_path.is_file():
        raise ValueError("Restore source must be a regular file.")
    check = sqlite3.connect(f"file:{source_path}?mode=ro", uri=True)
    try:
        result = check.execute("PRAGMA integrity_check").fetchone()
        if not result or result[0] != "ok":
            raise RuntimeError(f"Source database failed integrity check: {result}")
    finally:
        check.close()
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        backup_database(str(DB_PATH.with_name(DB_PATH.name + ".pre-restore.bak")))
    temporary = DB_PATH.with_suffix(DB_PATH.suffix + ".restore.tmp")
    shutil.copy2(source_path, temporary)
    os.replace(temporary, DB_PATH)
    return DB_PATH

def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="action", required=True)
    b = sub.add_parser("backup"); b.add_argument("--output")
    r = sub.add_parser("restore"); r.add_argument("source")
    args = parser.parse_args()
    path = backup_database(args.output) if args.action == "backup" else restore_database(args.source)
    print(path)

if __name__ == "__main__":
    main()
