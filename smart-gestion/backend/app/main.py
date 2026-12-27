"""SMART GESTION FastAPI application entrypoint."""


from __future__ import annotations
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.database import SessionLocal, engine
from app.db.seed import seed_database
from app.models import Base, User


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    try:
        Base.metadata.create_all(bind=engine)
        if settings.environment == "development":
            with SessionLocal() as db:
                if db.scalar(select(User.id).limit(1)) is None:
                    seed_database(db)
    except Exception:
        pass
    yield


def create_application() -> FastAPI:
    """Instantiate FastAPI application with LAN CORS, REST v1 routes, and built SPA static serving."""
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=_lifespan,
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

    import sys
    base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    dist_dir = base_dir / "frontend" / "dist"
    if (dist_dir / "index.html").is_file():
        if (dist_dir / "assets").is_dir():
            application.mount("/assets", StaticFiles(directory=str(dist_dir / "assets")), name="assets")
        if (dist_dir / "icons").is_dir():
            application.mount("/icons", StaticFiles(directory=str(dist_dir / "icons")), name="icons")

        from fastapi import HTTPException

        @application.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str) -> FileResponse:
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="Not Found")
            candidate = (dist_dir / full_path).resolve()
            if full_path and candidate.is_file() and dist_dir.resolve() in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(dist_dir / "index.html")

    return application


app = create_application()

if __name__ == "__main__":
    import os
    import uvicorn

    cert = os.environ.get("SG_SSL_CERT") or ""
    key = os.environ.get("SG_SSL_KEY") or ""
    if cert and key and Path(cert).is_file() and Path(key).is_file():
        uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("SG_PORT", "8443")), ssl_certfile=cert, ssl_keyfile=key)
    else:
        uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("SG_PORT", "8000")))
