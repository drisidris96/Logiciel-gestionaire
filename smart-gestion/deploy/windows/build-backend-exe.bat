@echo off
REM Build standalone single-folder SmartGestionBackend.exe using PyInstaller on Windows.
setlocal
set ROOT_DIR=%~dp0..\..
cd /d "%ROOT_DIR%\backend"

if not exist ".venv\Scripts\python.exe" (
    python -m venv .venv
)
".venv\Scripts\pip.exe" install -r requirements.txt pyinstaller

pushd "%ROOT_DIR%\frontend"
call npm ci
call npm run build
popd

".venv\Scripts\pyinstaller.exe" --noconfirm --onedir --name SmartGestionServer ^
    --add-data "%ROOT_DIR%\frontend\dist;frontend\dist" ^
    --hidden-import uvicorn.logging ^
    --hidden-import uvicorn.loops.auto ^
    --hidden-import uvicorn.protocols.http.auto ^
    --hidden-import uvicorn.lifespan.on ^
    app\main.py

echo Built Windows Backend bundle in backend\dist\SmartGestionServer\
