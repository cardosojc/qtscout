"""Create a fresh local SQLite database with the schema (+ optional seed).

    uv run python scripts/local_db.py local.db --seed you@example.pt --password ...

Applies migrations/*.sql, then, with --seed, adds an ADMIN profile with that
email and password, and the CA/RD meeting types. Used
for local development (`DATABASE_URL=sqlite:///./local.db`) and by the
Playwright E2E run, which gets a throwaway database instead of real data.
"""

import argparse
import sqlite3
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.auth import hash_password  # noqa: E402
from app.migrate import migrate  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", type=Path)
    parser.add_argument("--seed", metavar="EMAIL", help="create an ADMIN profile for EMAIL")
    parser.add_argument("--name", help="profile name (default: the email's local part)")
    parser.add_argument("--username", help="profile username (default: the email's local part)")
    parser.add_argument("--password", help="the profile's password")
    args = parser.parse_args()

    args.path.unlink(missing_ok=True)
    conn = sqlite3.connect(args.path)
    migrate(conn)

    if args.seed:
        now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")
        email = args.seed.strip().lower()
        local_part = email.split("@")[0]
        username = args.username or local_part
        name = args.name or local_part
        profile_id = str(uuid.uuid4())
        conn.execute(
            'INSERT INTO profiles (id, username, email, name, role, roles, "createdAt", '
            '"updatedAt") VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            (profile_id, username, email, name, "ADMIN", "[]", now, now),
        )
        if args.password:
            conn.execute(
                'INSERT INTO credentials ("profileId", "passwordHash", "updatedAt") '
                "VALUES (?, ?, ?)",
                (profile_id, hash_password(args.password), now),
            )
        for code, name, description in (
            ("CA", "Conselho de Agrupamento", "Reunião do conselho"),
            ("RD", "Reunião de Direção", "Reunião da direção"),
        ):
            conn.execute(
                'INSERT INTO meeting_types (id, code, name, description, "createdAt", '
                '"updatedAt") VALUES (?, ?, ?, ?, ?, ?)',
                (uuid.uuid4().hex, code, name, description, now, now),
            )
    conn.commit()
    conn.close()
    print(f"Created {args.path}" + (f" (seeded {args.seed})" if args.seed else ""))


if __name__ == "__main__":
    main()
