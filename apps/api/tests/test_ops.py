"""Migrations, backups and the import from D1, on database files."""

import gzip
import sqlite3
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from app import backup, migrate
from app.config import get_settings
from app.models import Base

ROOT = Path(__file__).parents[1]
INSERT = "INSERT INTO profiles (id, username, email, name) VALUES (?, ?, ?, ?)"


@pytest.fixture
def file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    path = tmp_path / "data" / "qtscout.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path}")
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path / "backups"))
    get_settings.cache_clear()
    yield path
    get_settings.cache_clear()


def _names(path: Path) -> list[str]:
    conn = sqlite3.connect(path)
    try:
        return [n for (n,) in conn.execute("SELECT name FROM profiles ORDER BY name")]
    finally:
        conn.close()


def _add(path: Path, name: str) -> None:
    conn = sqlite3.connect(path)
    conn.execute(INSERT, (name, name, name, name))
    conn.commit()
    conn.close()


def test_schema_matches_models(file: Path) -> None:
    migrate.main()
    conn = sqlite3.connect(file)
    for table in Base.metadata.sorted_tables:
        found = {row[1] for row in conn.execute(f'PRAGMA table_info("{table.name}")')}
        assert found == {c.name for c in table.columns}, table.name
    conn.close()


def test_migrations_run_once_and_whole(
    file: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    migrate.main()
    _add(file, "Ana")
    migrate.main()
    assert _names(file) == ["Ana"]

    bad = tmp_path / "migrations"
    bad.mkdir()
    (bad / "0004_bad.sql").write_text("CREATE TABLE half (id);\nINSERT INTO nowhere VALUES (1);")
    monkeypatch.setattr(migrate, "MIGRATIONS", bad)
    with pytest.raises(sqlite3.Error):
        migrate.main()
    conn = sqlite3.connect(file)
    assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'half'").fetchone()
    names = [n for (n,) in conn.execute("SELECT name FROM schema_migrations")]
    assert len(names) == 3 and "0004_bad.sql" not in names
    conn.close()


def test_backup_and_restore(file: Path) -> None:
    migrate.main()
    _add(file, "Ana")
    saved = backup.backup_now()
    assert (saved.parent / "last-success").exists()
    assert not list(saved.parent.glob(".partial*"))
    _add(file, "Rui")
    in_use = sqlite3.connect(file)  # as the API has it
    assert in_use.execute("SELECT count(*) FROM profiles").fetchone() == (2,)
    backup.restore(saved.name)
    assert in_use.execute("SELECT count(*) FROM profiles").fetchone() == (1,)
    in_use.close()
    assert _names(file) == ["Ana"]


def test_damaged_backup_is_not_restored(file: Path) -> None:
    migrate.main()
    _add(file, "Ana")
    folder = backup._dir()
    folder.mkdir()
    (folder / "qtscout-x.db.gz").write_bytes(gzip.compress(b"not a database" * 100))
    with pytest.raises(sqlite3.Error):
        backup.restore("qtscout-x.db.gz")
    assert _names(file) == ["Ana"]


def test_missing_database_is_no_backup(file: Path) -> None:
    file.parent.mkdir()
    with pytest.raises(sqlite3.Error):
        backup.backup_now()
    assert not file.exists() and not (backup._dir() / "last-success").exists()


def test_import_from_d1(file: Path, tmp_path: Path) -> None:
    """With a stand-in for wrangler that answers from a SQLite file."""
    migrate.main()
    for i in range(450):  # more than a page
        _add(file, f"P{i:03}")
    conn = sqlite3.connect(file)
    conn.execute("INSERT INTO meeting_search VALUES ('m1', 'CA-1', 'Sede', 'Reunião', '')")
    for table in ("credentials", "password_links", "sessions", "schema_migrations"):
        conn.execute(f"DROP TABLE {table}")
    conn.commit()
    conn.close()
    fake = tmp_path / "wrangler.py"
    fake.write_text(
        "import json, sqlite3, sys\n"
        f"c = sqlite3.connect({str(file)!r}); c.row_factory = sqlite3.Row\n"
        "rows = [dict(r) for r in c.execute(sys.argv[-1])]\n"
        "print(json.dumps([{'results': rows, 'success': True}]))\n"
    )
    out = tmp_path / "import.db"
    run = [sys.executable, str(ROOT / "scripts/import_d1.py"), str(out)]
    subprocess.run([*run, "--wrangler", f"{sys.executable} {fake}"], check=True)
    assert _names(out) == _names(file)
    conn = sqlite3.connect(out)
    match = "SELECT meeting_id FROM meeting_search WHERE meeting_search MATCH 'reuniao'"
    assert conn.execute(match).fetchall() == [("m1",)]
    conn.close()
