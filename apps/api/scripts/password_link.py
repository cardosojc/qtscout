"""Print a one-time link to set a user's password: for the first admin, or if
every admin forgot theirs. In the api container:

    python scripts/password_link.py you@example.pt [--create "Your Name"]

--create makes the (ADMIN) user first, for a new, empty database.
"""

import argparse
import sys
from pathlib import Path

from sqlalchemy import func, select

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.auth import create_password_link, password_link_path  # noqa: E402
from app.db import SessionLocal, get_engine  # noqa: E402
from app.models import Profile  # noqa: E402
from app.models.enums import UserRole  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("email")
    parser.add_argument("--create", metavar="NAME", help="create the user, as ADMIN")
    args = parser.parse_args()
    email = args.email.strip().lower()

    with SessionLocal(bind=get_engine()) as session:
        profile = session.scalar(select(Profile).where(func.lower(Profile.email) == email))
        if profile is None:
            if not args.create:
                raise SystemExit("No user with that email (--create NAME makes one)")
            profile = Profile(
                email=email, name=args.create, username=email.split("@")[0], role=UserRole.ADMIN
            )
            session.add(profile)
            session.commit()
        path = password_link_path(create_password_link(session, profile.id))
    print(f"Open this on the app's address, within 7 days: {path}")


if __name__ == "__main__":
    main()
