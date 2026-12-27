@echo off
setlocal
set "APP_DIR=%~dp0"
set "SERVER_DIR=%APP_DIR%server"
set "CLIENT_DIR=%APP_DIR%client"

if not exist "%SERVER_DIR%\.env" (
  (
    echo DATABASE_URL=sqlite:///smart_gestion.db
    echo ENVIRONMENT=production
  ) > "%SERVER_DIR%\.env"
)

if not exist "%CLIENT_DIR%\smart-gestion-client.ini" (
  (
    echo [client]
    echo server_url=http://127.0.0.1:8000
  ) > "%CLIENT_DIR%\smart-gestion-client.ini"
)

rem Start local SQLite server in background if not already running
tasklist /FI "IMAGENAME eq SmartGestionServer.exe" 2>NUL | find /I "SmartGestionServer.exe" >NUL
if errorlevel 1 (
  start "" /B /D "%SERVER_DIR%" "%SERVER_DIR%\SmartGestionServer.exe"
  timeout /t 3 /nobreak >NUL
)

rem Launch SMART GESTION Legacy Electron Client (x64 or x86)
if exist "%CLIENT_DIR%\SMART-GESTION-Legacy-x64.exe" (
  start "" /D "%CLIENT_DIR%" "%CLIENT_DIR%\SMART-GESTION-Legacy-x64.exe"
) else if exist "%CLIENT_DIR%\SMART-GESTION-Legacy-x86.exe" (
  start "" /D "%CLIENT_DIR%" "%CLIENT_DIR%\SMART-GESTION-Legacy-x86.exe"
)

endlocal
exit /b 0
