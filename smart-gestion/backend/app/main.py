"""SMART GESTION FastAPI application entrypoint."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import settings


def create_application() -> FastAPI:
    """Instantiate FastAPI application with LAN CORS and REST v1 routes."""
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "SMART GESTION — Offline-First Multi-Activity Business Management System "
            "(DZD, Arabic/French/English, Windows Central Server + Android PWA)"
        ),
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.cors_allow_all_lan else ["http://localhost:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(api_router, prefix=settings.api_v1_prefix)
    return application


app = create_application()
