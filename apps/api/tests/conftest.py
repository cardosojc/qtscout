"""Hermetic test env — dummy settings, and an in-memory SQLite database with the
app's schema (migrations/) for the `db`/`client` fixtures. Environment variables
take precedence over the .env file in pydantic-settings, so these override any
local .env during tests.
"""

import os
import sqlite3
from collections.abc import Iterator

import pytest

os.environ["DATABASE_URL"] = "sqlite://"


@pytest.fixture
def db() -> Iterator[None]:
    """Fresh in-memory database with the schema applied."""
    from sqlalchemy import text

    from app import db as app_db
    from app.migrate import migrate

    app_db._engine = None  # new in-memory database per test
    engine = app_db.get_engine()
    raw = engine.raw_connection()
    try:
        assert isinstance(raw.driver_connection, sqlite3.Connection)
        migrate(raw.driver_connection)
    finally:
        raw.close()
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    yield
    engine.dispose()
    app_db._engine = None
