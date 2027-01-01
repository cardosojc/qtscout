"""Bring the SQLite database up to date: `python -m app.migrate`.

Applies the files of migrations/ that the database doesn't have yet, in order,
each in a transaction of its own, and notes them in `schema_migrations`. Runs
when the API container starts. If one fails, the database stays as it was before
that file and the API doesn't start.
"""

import sqlite3
from pathlib import Path

from sqlalchemy import make_url

from app.config import get_settings

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations"


def migrate(conn: sqlite3.Connection) -> list[str]:
    """Apply the missing migrations; returns their names."""
    conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY)")
    conn.commit()
    done = {name for (name,) in conn.execute("SELECT name FROM schema_migrations")}
    applied = []
    for file in sorted(MIGRATIONS.glob("*.sql")):
        if file.name in done:
            continue
        try:
            conn.executescript(
                f"BEGIN;\n{file.read_text()}\n"
                f"INSERT INTO schema_migrations VALUES ('{file.name}');\nCOMMIT;"
            )
        except sqlite3.Error:
            conn.rollback()
            raise
        applied.append(file.name)
    return applied


def database_path() -> Path:
    path = make_url(get_settings().database_url).database
    if not path:
        raise SystemExit("DATABASE_URL must name a file: sqlite:////data/qtscout.db")
    return Path(path)


def main() -> None:
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        applied = migrate(conn)
    finally:
        conn.close()
    print(f"Database {path}: " + (f"applied {', '.join(applied)}" if applied else "up to date"))


if __name__ == "__main__":
    main()
