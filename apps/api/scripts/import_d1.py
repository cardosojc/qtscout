"""One-off: copy the data of the old Cloudflare D1 database into a new SQLite file.

    npx wrangler@4 login
    uv run python scripts/import_d1.py qtscout-import.db

Only reads from D1. Makes the file with the current schema, copies every table
and checks that every row arrived. The file holds personal data: delete it once
it's on the server (DEPLOY.md, "Moving from Cloudflare").
"""

import argparse
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.migrate import migrate  # noqa: E402
from app.models import Base  # noqa: E402

# New with the app's own login: not in D1.
NEW_TABLES = {"credentials", "password_links", "sessions"}
PAGE = 200


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--database", default="qtscout", help="the D1 database's name")
    parser.add_argument(
        "--wrangler", default="npx --yes wrangler@4", help="how to run wrangler (for tests)"
    )
    args = parser.parse_args()
    if args.path.exists():
        raise SystemExit(f"{args.path} already exists")

    def query(sql: str) -> list[dict[str, Any]]:
        command = [*args.wrangler.split(), "d1", "execute", args.database]
        out = subprocess.run(
            [*command, "--remote", "--json", "--command", sql], check=True, stdout=subprocess.PIPE
        )
        rows: list[dict[str, Any]] = json.loads(out.stdout)[0]["results"]
        return rows

    os.umask(0o077)
    conn = sqlite3.connect(args.path)
    migrate(conn)
    # The search index has no model.
    tables = [t.name for t in Base.metadata.sorted_tables if t.name not in NEW_TABLES]
    for table in [*tables, "meeting_search"]:
        expected = query(f'SELECT count(*) AS n FROM "{table}"')[0]["n"]
        for offset in range(0, expected, PAGE):
            page = f"ORDER BY rowid LIMIT {PAGE} OFFSET {offset}"
            for row in query(f'SELECT * FROM "{table}" {page}'):
                columns = ", ".join(f'"{c}"' for c in row)
                marks = ", ".join("?" for _ in row)
                conn.execute(
                    f'INSERT INTO "{table}" ({columns}) VALUES ({marks})', tuple(row.values())
                )
        found = conn.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
        print(f"{table}: {found} of {expected}")
        if found != expected:
            raise SystemExit("Not every row arrived (is the old app still in use?)")
    broken = conn.execute("PRAGMA foreign_key_check").fetchall()
    if broken:
        raise SystemExit(f"Rows that point at missing ones: {broken}")
    conn.commit()
    conn.close()
    print(f"Done: {args.path}")


if __name__ == "__main__":
    main()
