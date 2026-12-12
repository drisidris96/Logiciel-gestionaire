@echo off
REM ============================================================================
REM SMART GESTION — Windows Local Central Server Startup Script (Phase 1)
REM Runs offline on local Wi-Fi / Ethernet LAN without requiring internet access
REM ============================================================================
title SMART GESTION — Local Central Server
cd /d "%~dp0..\.."

echo [1/4] Starting PostgreSQL 16 via Docker Compose...
docker compose up -d postgres
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Docker Compose failed to start PostgreSQL. Ensure Docker Desktop is running.
    pause
    exit /b 1
)

echo [2/4] Running Alembic database migrations...
cd backend
if exist .venv\Scripts\activate.bat (
    call .venv\Scripts\activate.bat
)
alembic upgrade head

echo [3/4] Ensuring initial organization, roles, and DZD currency seed data...
python -m app.db.seed

echo [4/4] Starting SMART GESTION FastAPI LAN Server on 0.0.0.0:8000...
start "SMART GESTION API" cmd /k "uvicorn app.main:app --host 0.0.0.0 --port 8000"

cd ..\frontend
echo Starting SMART GESTION PWA Server on 0.0.0.0:5173...
npm run dev -- --host 0.0.0.0 --port 5173
