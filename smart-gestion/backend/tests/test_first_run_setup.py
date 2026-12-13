"""Tests for First-Run Administrator Setup Wizard (no default production passwords)."""

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import get_db
from app.main import app
from app.models import Base


def test_first_run_setup_creates_unique_admin_and_blocks_re_setup() -> None:
    eng = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=eng)
    LocalSession = sessionmaker(bind=eng, autoflush=False, autocommit=False)

    def _override():
        db = LocalSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override
    try:
        c = TestClient(app)
        assert c.get("/api/v1/auth/setup-status").json()["needs_setup"] is True

        # Reject default dev password
        bad = c.post(
            "/api/v1/auth/setup-admin",
            json={
                "full_name": "Director",
                "username": "director",
                "email": "dir@company.dz",
                "password": "SmartGestion@2026",
            },
        )
        assert bad.status_code == 400

        # Create unique admin
        ok = c.post(
            "/api/v1/auth/setup-admin",
            json={
                "full_name": "Director",
                "username": "director",
                "email": "dir@company.dz",
                "password": "UniqueProdPassword!99",
            },
        )
        assert ok.status_code == 201, ok.text
        assert ok.json()["access_token"]
        assert c.get("/api/v1/auth/setup-status").json()["needs_setup"] is False

        # Existing installation cannot be overwritten (409)
        again = c.post(
            "/api/v1/auth/setup-admin",
            json={
                "full_name": "Attacker",
                "username": "hacker",
                "email": "h@x.com",
                "password": "AnotherPassword!99",
            },
        )
        assert again.status_code == 409

        # Default dev cashier account must not exist
        assert (
            c.post("/api/v1/auth/login", json={"username_or_email": "cashier", "password": "Cashier@2026"}).status_code
            == 401
        )
        # Unique admin logs in cleanly
        assert (
            c.post(
                "/api/v1/auth/login",
                json={"username_or_email": "director", "password": "UniqueProdPassword!99"},
            ).status_code
            == 200
        )
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=eng)
        eng.dispose()
