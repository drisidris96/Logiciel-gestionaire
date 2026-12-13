@echo off
REM SMART GESTION - Production Windows LAN HTTPS (:8443) Launcher
setlocal enabledelayedexpansion

set ROOT_DIR=%~dp0..\..
cd /d "%ROOT_DIR%\backend"

if not exist ".venv\Scripts\uvicorn.exe" (
    echo [ERROR] Python virtualenv not found in backend\.venv
    exit /b 1
)

if not exist "%ROOT_DIR%\frontend\dist\index.html" (
    echo [INFO] Building production frontend...
    pushd "%ROOT_DIR%\frontend"
    call npm run build
    popd
)

set SSL_CERT=%~dp0certs\smart-gestion-lan.crt
set SSL_KEY=%~dp0certs\smart-gestion-lan.key

if exist "%SSL_CERT%" if exist "%SSL_KEY%" (
    echo [INFO] Starting SMART GESTION HTTPS server on https://0.0.0.0:8443
    ".venv\Scripts\uvicorn.exe" app.main:app --host 0.0.0.0 --port 8443 --ssl-certfile "%SSL_CERT%" --ssl-keyfile "%SSL_KEY%"
) else (
    echo [WARN] TLS cert/key not found in deploy\windows\certs\. Run generate-lan-cert.ps1 first.
    echo [INFO] Falling back to HTTP on http://0.0.0.0:8000
    ".venv\Scripts\uvicorn.exe" app.main:app --host 0.0.0.0 --port 8000
)
