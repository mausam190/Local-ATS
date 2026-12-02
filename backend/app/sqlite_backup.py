"""Create a consistent local SQLite snapshot, including committed WAL pages."""
import argparse
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4


def copy_database(source: Path, target: Path) -> None:
    uri = source.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst, pages=256)


def restore_test(snapshot: Path) -> None:
    with TemporaryDirectory(dir=snapshot.parent) as folder:
        restored = Path(folder) / "restored.sqlite3"
        copy_database(snapshot, restored)
        with closing(sqlite3.connect(restored)) as db:
            if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Restored database failed integrity check")
            if db.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("Restored database failed foreign key check")
            db.execute("SELECT version_num FROM alembic_version").fetchone()
            db.execute("SELECT id FROM candidates LIMIT 1").fetchone()


def backup(source: Path, destination: Path) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    target = destination / f"ats-{stamp}-{uuid4().hex[:8]}.sqlite3"
    partial = target.with_suffix(".partial")
    try:
        copy_database(source, partial)
        restore_test(partial)
        partial.replace(target)
    finally:
        partial.unlink(missing_ok=True)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--destination", type=Path)
    group.add_argument("--restore-test", type=Path)
    args = parser.parse_args()
    if args.restore_test:
        restore_test(args.restore_test)
        print("Restore test passed")
    elif args.source:
        print("Verified backup:", backup(args.source, args.destination).name)
    else:
        parser.error("--destination requires --source")
