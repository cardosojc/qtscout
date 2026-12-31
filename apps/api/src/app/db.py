"""Sync SQLAlchemy engine + session on a SQLite file (`DATABASE_URL`).

One API process uses the file. Handlers are `async def` and call the session
without `await`: the statements are local and short. The schema is
migrations/*.sql, applied by app/migrate.py.
"""

from collections.abc import Generator, Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import get_settings


def _make_engine() -> Engine:
    url = get_settings().database_url
    kwargs: dict[str, Any] = {"connect_args": {"check_same_thread": False}}
    if url in ("sqlite://", "sqlite:///:memory:"):
        kwargs["poolclass"] = StaticPool
    eng = create_engine(url, **kwargs)

    @event.listens_for(eng, "connect")
    def _fk_on(dbapi_conn: Any, _rec: Any) -> None:
        # SQLite only enforces foreign keys when asked to, per connection.
        dbapi_conn.execute("PRAGMA foreign_keys = ON")

    return eng


_engine: Engine | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = _make_engine()
    return _engine


SessionLocal = sessionmaker(expire_on_commit=False, class_=Session)


def get_session() -> Generator[Session]:
    """FastAPI dependency yielding a request-scoped session."""
    with SessionLocal(bind=get_engine()) as session:
        yield session


def _to_sqlite(value: Any) -> Any:
    # Datetimes in SQLAlchemy's SQLite text format (what the ORM stores).
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S.%f")
    return value


def atomic_batch(session: Session, statements: Sequence[tuple[str, Sequence[Any]]]) -> None:
    """Run raw SQL statements in one transaction: all of them land, or none."""
    session.commit()  # land anything pending before the raw transaction
    raw = session.connection().connection.driver_connection
    assert raw is not None
    with raw:  # sqlite3: commits on success, rolls back on error
        for sql, params in statements:
            raw.execute(sql, tuple(_to_sqlite(p) for p in params))
