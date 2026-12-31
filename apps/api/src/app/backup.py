"""Database backups: the `backup` service of the repo root's compose.yaml.

    python -m app.backup daily            what the service runs
    python -m app.backup now              a backup right away
    python -m app.backup restore <file>   replaces the database with one of them

A backup is a gzipped copy of the SQLite file in BACKUP_DIR, taken while the app
is in use and checked before it counts. They are kept for BACKUP_KEEP_DAYS and,
if BACKUP_REMOTE (an rclone remote and folder) is set, copied there too.
"""

import gzip
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.migrate import database_path


def _dir() -> Path:
    return Path(os.environ.get("BACKUP_DIR", "/backups"))


def _keep_days() -> int:
    return int(os.environ.get("BACKUP_KEEP_DAYS") or 90)


def _check(conn: sqlite3.Connection) -> None:
    result = conn.execute("PRAGMA integrity_check").fetchone()[0]
    if result != "ok":
        raise RuntimeError(f"The copy is damaged: {result}")
    conn.execute("SELECT count(*) FROM profiles")


def _open_existing(path: Path) -> sqlite3.Connection:
    # Never creates it: an empty database in place of a missing one isn't a backup.
    return sqlite3.connect(f"{path.resolve().as_uri()}?mode=rw", uri=True)


def backup_now() -> Path:
    folder = _dir()
    folder.mkdir(parents=True, exist_ok=True)
    now = datetime.now(UTC)
    target = folder / f"qtscout-{now:%Y%m%dT%H%M%SZ}.db.gz"
    with tempfile.TemporaryDirectory(dir=folder, prefix=".partial-") as tmp:
        copy, packed = Path(tmp) / "copy.db", Path(tmp) / "copy.db.gz"
        source, dest = _open_existing(database_path()), sqlite3.connect(copy)
        try:
            source.backup(dest)
            _check(dest)
        finally:
            source.close()
            dest.close()
        with copy.open("rb") as src, gzip.open(packed, "wb") as out:
            shutil.copyfileobj(src, out)
        packed.rename(target)

    oldest = (now - timedelta(days=_keep_days())).timestamp()
    for old in folder.glob("qtscout-*.db.gz"):
        if old.stat().st_mtime < oldest:
            old.unlink()
    remote = os.environ.get("BACKUP_REMOTE")
    if remote:
        # Added and aged there, not mirrored: an empty server doesn't empty it.
        rclone = ["rclone", "--include", "qtscout-*.db.gz"]
        subprocess.run([*rclone, "copy", str(folder), remote], check=True)
        subprocess.run([*rclone, "delete", remote, "--min-age", f"{_keep_days()}d"], check=True)
    (folder / "last-success").write_text(now.date().isoformat())
    return target


def restore(name: str) -> None:
    """Replace the database's contents, all or nothing, also while in use."""
    file = _dir() / Path(name).name
    with tempfile.TemporaryDirectory() as tmp:
        copy = Path(tmp) / "copy.db"
        with gzip.open(file, "rb") as src, copy.open("wb") as out:
            shutil.copyfileobj(src, out)
        source, dest = sqlite3.connect(copy), _open_existing(database_path())
        try:
            _check(source)
            source.backup(dest)
        finally:
            source.close()
            dest.close()


def daily() -> None:
    hour = int(os.environ.get("BACKUP_HOUR") or 3)
    done = _dir() / "last-success"
    while True:
        now = datetime.now(UTC)
        last = done.read_text() if done.exists() else None
        # The first one doesn't wait for the hour. A failed one is tried again.
        if last is None or (last != now.date().isoformat() and now.hour >= hour):
            try:
                print(f"Backup done: {backup_now().name}", flush=True)
            except Exception as err:
                print(f"Backup failed, trying again in 10 minutes: {err!r}", flush=True)
        time.sleep(600)


def main() -> None:
    os.umask(0o077)
    match sys.argv[1:]:
        case ["daily"]:
            daily()
        case ["now"]:
            print(f"Backup done: {backup_now().name}")
        case ["restore", name]:
            restore(name)
            print(f"Restored: {name}. Restart the API if the backup is older than the app.")
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
