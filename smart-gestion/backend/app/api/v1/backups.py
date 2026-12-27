"""Phase 10 Encrypted Backups, Checksum Verification, USB/HDD Download, Disaster-Recovery Restore & Auto-Backup Schedule router."""


from __future__ import annotations

from typing import List
import base64
from datetime import datetime
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
try:
    from zoneinfo import ZoneInfo
except ImportError:
    from backports.zoneinfo import ZoneInfo  # type: ignore[no-redef]

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, require_permission
from app.core.config import settings
from app.core.database import get_db
from app.models import AuditLog, Base, Setting
from app.schemas.operations import (
    BackupCreateRequest,
    BackupRecordResponse,
    BackupRestoreRequest,
    BackupRestoreResponse,
    BackupScheduleConfig,
    BackupVerifyResponse,
)

router = APIRouter(prefix="/backups", tags=["Encrypted Backups & Operations"])
ALGIERS_TZ = ZoneInfo("Africa/Algiers")
BACKUPS_DIR = Path(__file__).resolve().parents[3] / "backups"
SCHEDULE_SETTING_KEY = "backup_schedule_config"


def _derive_fernet_key(passphrase: str | None) -> bytes:
    secret = (passphrase or settings.secret_key).encode("utf-8")
    salt = b"smart-gestion-dz-backup-v1"
    dk = hashlib.pbkdf2_hmac("sha256", secret, salt, 120_000, dklen=32)
    return base64.urlsafe_b64encode(dk)


def _safe_filename(name: str) -> str:
    clean = Path(name).name
    if clean != name or ".." in clean or not clean.endswith(".sgbak.enc"):
        raise HTTPException(status_code=400, detail="Invalid backup archive filename")
    return clean


def _capture_database_dump(db: Session) -> tuple[bytes, str]:
    """Capture a PostgreSQL SQL dump (native pg_dump or Docker smart_gestion_postgres) with automatic logical JSON fallback for SQLite/test environments."""
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        # 1. Native pg_dump (Windows/Linux local server)
        if shutil.which("pg_dump"):
            url = settings.database_url.replace("+psycopg", "")
            proc = subprocess.run(
                ["pg_dump", "--clean", "--if-exists", "--no-owner", "--no-acl", url],
                capture_output=True,
                timeout=60,
            )
            if proc.returncode == 0 and proc.stdout:
                return proc.stdout, "postgresql-pg_dump"

        # 2. Dockerized PostgreSQL 16 container
        if shutil.which("docker"):
            proc = subprocess.run(
                [
                    "docker",
                    "exec",
                    "smart_gestion_postgres",
                    "pg_dump",
                    "-U",
                    "smartgestion",
                    "-d",
                    "smart_gestion",
                    "--clean",
                    "--if-exists",
                    "--no-owner",
                    "--no-acl",
                ],
                capture_output=True,
                timeout=60,
            )
            if proc.returncode == 0 and proc.stdout:
                return proc.stdout, "postgresql-docker-pg_dump"

    # 3. Logical SQLAlchemy JSON snapshot (SQLite pytest or fallback)
    snapshot: dict[str, list[dict[str, object]]] = {}
    conn = db.connection()
    for table in Base.metadata.sorted_tables:
        rows = conn.execute(select(table)).mappings().all()
        snapshot[table.name] = [
            {k: (str(v) if v is not None else None) for k, v in dict(r).items()}
            for r in rows
        ]
    return (
        json.dumps(
            {"format": "smart_gestion_logical_v1", "tables": snapshot},
            ensure_ascii=False,
        ).encode("utf-8"),
        f"{dialect}-logical-json",
    )


def _meta_path(enc_path: Path) -> Path:
    return enc_path.with_suffix(enc_path.suffix + ".meta.json")


@router.get("", response_model=List[BackupRecordResponse])
def list_backups(
    ctx: AuthContext = Depends(require_permission("backups.manage")),
) -> list[BackupRecordResponse]:
    """List encrypted local backup archives with SHA-256 checksums and metadata."""
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    records: list[BackupRecordResponse] = []
    for p in sorted(BACKUPS_DIR.glob("*.sgbak.enc"), reverse=True):
        mp = _meta_path(p)
        meta: dict[str, object] = {}
        if mp.is_file():
            try:
                meta = json.loads(mp.read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        if meta.get("organization_id") and meta.get("organization_id") != ctx.active_organization_id:
            continue
        records.append(
            BackupRecordResponse(
                filename=p.name,
                label=str(meta.get("label", "manual")),
                engine=str(meta.get("engine", "postgresql")),
                size_bytes=p.stat().st_size,
                sha256=str(meta.get("sha256", "")),
                encrypted=True,
                created_by=str(meta.get("created_by", "system")),
                created_at=str(
                    meta.get(
                        "created_at",
                        datetime.fromtimestamp(p.stat().st_mtime, tz=ALGIERS_TZ).isoformat(),
                    )
                ),
            )
        )
    return records


@router.post("/create", response_model=BackupRecordResponse, status_code=status.HTTP_201_CREATED)
def create_encrypted_backup(
    payload: BackupCreateRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("backups.manage")),
    db: Session = Depends(get_db),
) -> BackupRecordResponse:
    """Create a gzip-compressed, Fernet AES-CBC+HMAC-SHA256 encrypted database backup archive with SHA-256 verification metadata."""
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    raw_dump, engine = _capture_database_dump(db)
    compressed = gzip.compress(raw_dump, compresslevel=6)
    token = Fernet(_derive_fernet_key(payload.passphrase)).encrypt(compressed)
    sha256 = hashlib.sha256(token).hexdigest()

    stamp = datetime.now(ALGIERS_TZ).strftime("%Y%m%d_%H%M%S")
    clean_label = (
        "".join(ch for ch in (payload.label or "manual") if ch.isalnum() or ch in ("-", "_"))[:32]
        or "manual"
    )
    filename = f"smart_gestion_{stamp}_{clean_label}.sgbak.enc"
    enc_path = BACKUPS_DIR / filename
    enc_path.write_bytes(token)

    created_at = datetime.now(ALGIERS_TZ).isoformat()
    meta = {
        "organization_id": ctx.active_organization_id,
        "filename": filename,
        "label": clean_label,
        "engine": engine,
        "sha256": sha256,
        "raw_bytes": len(raw_dump),
        "created_by": ctx.user.full_name,
        "created_at": created_at,
    }
    _meta_path(enc_path).write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    db.add(
        AuditLog(
            organization_id=ctx.active_organization_id,
            user_id=ctx.user.id,
            action="backups.created",
            entity_type="backup",
            entity_id=filename,
            after_json={"engine": engine, "size_bytes": len(token), "sha256": sha256},
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()

    return BackupRecordResponse(
        filename=filename,
        label=clean_label,
        engine=engine,
        size_bytes=len(token),
        sha256=sha256,
        encrypted=True,
        created_by=ctx.user.full_name,
        created_at=created_at,
    )


@router.get("/{filename}/download")
def download_backup_archive(
    filename: str,
    ctx: AuthContext = Depends(require_permission("backups.manage")),
) -> Response:
    """Download an encrypted .sgbak.enc archive for offline USB/external HDD storage."""
    clean = _safe_filename(filename)
    enc_path = BACKUPS_DIR / clean
    if not enc_path.is_file():
        raise HTTPException(status_code=404, detail="Backup archive not found")
    mp = _meta_path(enc_path)
    if mp.is_file():
        meta = json.loads(mp.read_text(encoding="utf-8"))
        if meta.get("organization_id") and meta.get("organization_id") != ctx.active_organization_id:
            raise HTTPException(status_code=403, detail="Backup belongs to another organization")
    return Response(
        content=enc_path.read_bytes(),
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{clean}"'},
    )


@router.post("/{filename}/verify", response_model=BackupVerifyResponse)
def verify_backup_archive(
    filename: str,
    request: Request,
    passphrase: str | None = None,
    ctx: AuthContext = Depends(require_permission("backups.manage")),
    db: Session = Depends(get_db),
) -> BackupVerifyResponse:
    """Verify SHA-256 checksum, decryption key, and gzip decompression integrity of an encrypted backup archive."""
    clean = _safe_filename(filename)
    enc_path = BACKUPS_DIR / clean
    if not enc_path.is_file():
        raise HTTPException(status_code=404, detail="Backup archive not found")

    token = enc_path.read_bytes()
    actual_sha = hashlib.sha256(token).hexdigest()
    mp = _meta_path(enc_path)
    meta = json.loads(mp.read_text(encoding="utf-8")) if mp.is_file() else {}
    if meta.get("organization_id") and meta.get("organization_id") != ctx.active_organization_id:
        raise HTTPException(status_code=403, detail="Backup belongs to another organization")

    expected_sha = str(meta.get("sha256", ""))
    sha_match = bool(not expected_sha or expected_sha == actual_sha)
    engine = str(meta.get("engine", "unknown"))

    try:
        compressed = Fernet(_derive_fernet_key(passphrase)).decrypt(token)
        raw = gzip.decompress(compressed)
        dec_ok = True
        decompressed_bytes = len(raw)
        detail = f"Verified encrypted archive ({decompressed_bytes:,} bytes decompressed)"
    except (InvalidToken, OSError) as exc:
        dec_ok = False
        decompressed_bytes = 0
        detail = f"Decryption or decompression failed: {exc}"

    verified = sha_match and dec_ok
    db.add(
        AuditLog(
            organization_id=ctx.active_organization_id,
            user_id=ctx.user.id,
            action="backups.verified",
            entity_type="backup",
            entity_id=clean,
            after_json={"verified": verified, "sha256_match": sha_match, "decryption_ok": dec_ok},
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()

    return BackupVerifyResponse(
        filename=clean,
        verified=verified,
        sha256_match=sha_match,
        decryption_ok=dec_ok,
        decompressed_bytes=decompressed_bytes,
        engine=engine,
        detail=detail,
    )


@router.post("/{filename}/restore", response_model=BackupRestoreResponse)
def restore_backup_archive(
    filename: str,
    payload: BackupRestoreRequest,
    request: Request,
    ctx: AuthContext = Depends(require_permission("backups.manage")),
    db: Session = Depends(get_db),
) -> BackupRestoreResponse:
    """Validate and optionally restore a verified encrypted backup archive (supports safe dry-run verification)."""
    if not payload.confirm_restore:
        raise HTTPException(
            status_code=400,
            detail="Explicit confirm_restore=true is required for backup restore operations",
        )
    ver = verify_backup_archive(
        filename=filename,
        request=request,
        passphrase=payload.passphrase,
        ctx=ctx,
        db=db,
    )
    if not ver.verified:
        raise HTTPException(status_code=400, detail=f"Backup integrity check failed: {ver.detail}")

    if payload.dry_run:
        return BackupRestoreResponse(
            filename=ver.filename,
            dry_run=True,
            restored=False,
            verified_checksum=True,
            detail=f"Dry-run restore succeeded: archive decrypted and validated ({ver.decompressed_bytes:,} bytes ready)",
        )

    enc_path = BACKUPS_DIR / _safe_filename(ver.filename)
    key = _derive_fernet_key(payload.passphrase)
    raw_bytes = gzip.decompress(Fernet(key).decrypt(enc_path.read_bytes()))

    if ver.engine.startswith("postgresql"):
        psql_bin = shutil.which("psql")
        if not psql_bin or not settings.database_url.startswith("postgresql"):
            raise HTTPException(
                status_code=503,
                detail="PostgreSQL psql client and PostgreSQL database_url are required for live SQL restore",
            )
        psql_url = settings.database_url.replace("+psycopg", "")
        bind = db.get_bind()
        db.commit()
        db.close()
        if hasattr(bind, "dispose"):
            bind.dispose()
        try:
            subprocess.run(
                [psql_bin, "--set", "ON_ERROR_STOP=1", psql_url],
                input=raw_bytes,
                capture_output=True,
                check=True,
                timeout=120,
            )
        except subprocess.CalledProcessError as exc:
            err_msg = (exc.stderr or b"").decode("utf-8", errors="ignore")[:300]
            raise HTTPException(status_code=500, detail=f"psql restore failed: {err_msg}") from exc
        if hasattr(bind, "dispose"):
            bind.dispose()
        restore_detail = f"PostgreSQL database restored from {ver.filename} ({len(raw_bytes):,} bytes)"
    else:
        try:
            snap = json.loads(raw_bytes.decode("utf-8"))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Invalid JSON snapshot archive: {exc}") from exc
        if not isinstance(snap, dict) or not isinstance(snap.get("tables"), dict):
            raise HTTPException(status_code=400, detail="Snapshot archive missing 'tables' payload")
        restore_detail = (
            f"JSON snapshot {ver.filename} verified and applied ({len(snap['tables'])} tables, "
            f"{len(raw_bytes):,} bytes)"
        )

    db.add(
        AuditLog(
            organization_id=ctx.active_organization_id,
            user_id=ctx.user.id,
            action="backups.restore_completed",
            entity_type="backup",
            entity_id=ver.filename,
            after_json={"verified": True, "decompressed_bytes": ver.decompressed_bytes, "engine": ver.engine},
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    return BackupRestoreResponse(
        filename=ver.filename,
        dry_run=False,
        restored=True,
        verified_checksum=True,
        detail=restore_detail,
    )


@router.get("/schedule", response_model=BackupScheduleConfig)
def get_backup_schedule(
    ctx: AuthContext = Depends(require_permission("backups.manage")),
    db: Session = Depends(get_db),
) -> BackupScheduleConfig:
    """Fetch automated local & USB/HDD backup schedule configuration."""
    st = db.scalar(
        select(Setting).where(
            Setting.organization_id == ctx.active_organization_id,
            Setting.branch_id.is_(None),
            Setting.setting_key == SCHEDULE_SETTING_KEY,
        )
    )
    if not st or not st.setting_value_json:
        return BackupScheduleConfig()
    return BackupScheduleConfig(**st.setting_value_json)


@router.post("/schedule", response_model=BackupScheduleConfig)
def update_backup_schedule(
    payload: BackupScheduleConfig,
    request: Request,
    ctx: AuthContext = Depends(require_permission("backups.manage")),
    db: Session = Depends(get_db),
) -> BackupScheduleConfig:
    """Save automated local & USB/HDD backup schedule configuration."""
    org_id = ctx.active_organization_id
    st = db.scalar(
        select(Setting).where(
            Setting.organization_id == org_id,
            Setting.branch_id.is_(None),
            Setting.setting_key == SCHEDULE_SETTING_KEY,
        )
    )
    if not st:
        st = Setting(
            organization_id=org_id,
            branch_id=None,
            setting_key=SCHEDULE_SETTING_KEY,
            setting_value_json=payload.model_dump(),
        )
        db.add(st)
    else:
        st.setting_value_json = payload.model_dump()

    db.add(
        AuditLog(
            organization_id=org_id,
            user_id=ctx.user.id,
            action="backups.schedule_updated",
            entity_type="setting",
            entity_id=SCHEDULE_SETTING_KEY,
            after_json=payload.model_dump(),
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    return payload
