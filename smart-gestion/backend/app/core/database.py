"""Database engine and transactional SQLAlchemy 2.0 session provider."""


from __future__ import annotations
from collections.abc import Generator
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings


def _build_engine(db_url: str):
    is_sqlite = db_url.startswith("sqlite")
    connect_args = {"check_same_thread": False} if is_sqlite else {}
    engine_kwargs = (
        {"connect_args": connect_args}
        if is_sqlite
        else {"pool_pre_ping": True, "pool_size": 10, "max_overflow": 20}
    )
    eng = create_engine(db_url, **engine_kwargs)
    if is_sqlite:
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return eng


engine = _build_engine(settings.database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Yield a database session scoped to the current request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
