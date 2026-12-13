"""Pytest fixtures providing an isolated relational database and seeded test client."""

from collections.abc import Generator
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.db.seed import seed_database
from app.main import app
from app.models import Base


@pytest.fixture(autouse=True)
def _isolate_file_dirs(tmp_path, monkeypatch) -> None:
    """Keep test-generated backups and customer attachments out of the source tree."""
    monkeypatch.setattr("app.api.v1.backups.BACKUPS_DIR", tmp_path / "backups")
    monkeypatch.setattr("app.api.v1.customers.ATTACHMENTS_DIR", tmp_path / "attachments")


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Create a fresh in-memory database with all 34 tables and seeded baseline records."""
    test_engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(test_engine, "connect")
    def _enable_fk(dbapi_conn, _record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    session = TestingSessionLocal()
    seed_database(session)
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """Yield a FastAPI TestClient wired to the isolated test session."""

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
