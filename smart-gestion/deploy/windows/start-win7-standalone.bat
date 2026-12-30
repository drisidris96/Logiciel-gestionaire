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

rem Start local SQLite server (Python 3.8 Win7 compatible) in background if not already running
tasklist /FI "IMAGENAME eq SmartGestionServerWin7.exe" 2>NUL | find /I "SmartGestionServerWin7.exe" >NUL
if errorlevel 1 (
  start "" /B /D "%SERVER_DIR%" "%SERVER_DIR%\SmartGestionServerWin7.exe"
)

rem Wait up to 30 seconds until port 8000 is LISTENING before opening Electron UI
set /a COUNT=0
:WAIT_PORT
netstat -ano 2>NUL | findstr ":8000 " | findstr "LISTENING" >NUL
if not errorlevel 1 goto LAUNCH_UI
set /a COUNT+=1
if %COUNT% GEQ 30 goto LAUNCH_UI
timeout /t 1 /nobreak >NUL
goto WAIT_PORT

:LAUNCH_UI

rem Launch SMART GESTION Legacy Electron Client (x64 or x86)
if exist "%CLIENT_DIR%\SMART-GESTION-Legacy-x64.exe" (
  start "" /D "%CLIENT_DIR%" "%CLIENT_DIR%\SMART-GESTION-Legacy-x64.exe"
) else if exist "%CLIENT_DIR%\SMART-GESTION-Legacy-x86.exe" (
  start "" /D "%CLIENT_DIR%" "%CLIENT_DIR%\SMART-GESTION-Legacy-x86.exe"
)

endlocal
exit /b 0
