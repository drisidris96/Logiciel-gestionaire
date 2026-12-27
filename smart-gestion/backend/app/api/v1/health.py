"""System and PostgreSQL connectivity health check endpoint."""


from __future__ import annotations
from datetime import datetime, timezone

UTC = timezone.utc

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.schemas.health import HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse)
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    """Verify FastAPI service status and active PostgreSQL connection."""
    db_status = "connected"
    dialect_name = db.get_bind().dialect.name
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "disconnected"

    return HealthResponse(
        status="ok" if db_status == "connected" else "degraded",
        app_name=settings.app_name,
        version=settings.app_version,
        database_status=db_status,
        database_engine=dialect_name,
        offline_lan_ready=True,
        default_currency=settings.default_currency,
        default_currency_symbol=settings.default_currency_symbol,
        default_language=settings.default_language,
        timezone=settings.default_timezone,
        server_time_utc=datetime.now(UTC),
    )
