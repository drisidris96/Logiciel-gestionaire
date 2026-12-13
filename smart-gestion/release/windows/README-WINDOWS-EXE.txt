SMART GESTION v1.0.0 — Windows 7 / 8 / 8.1 / 10 / 11 Executable Package
========================================================================

Included Executables:
1. SmartGestion.exe (32-bit Universal — runs on ALL Windows 7, 8, 8.1, 10, 11 32-bit & 64-bit PCs)
2. SmartGestion-Win7-8-10-11-x64.exe (Native 64-bit Windows 7 / 8 / 10 / 11)
3. SmartGestion-Win7-8-10-11-x86.exe (Native 32-bit Windows 7 / 8 / 10 / 11)

------------------------------------------------------------------------
SCENARIO A — Secondary / Client PC (Windows 7, 8, 10, or 11)
------------------------------------------------------------------------
No Python or PostgreSQL installation is required on client PCs!
1. Copy `SmartGestion.exe` and `smart-gestion-client.ini` to any folder or Desktop on the Windows 7/8/10/11 PC.
2. Open `smart-gestion-client.ini` in Notepad and set the Office Server IP (or Tailscale VPN IP):
   [network]
   server_url=https://192.168.1.100:8443
3. Double-click `SmartGestion.exe`. It opens SMART GESTION in Desktop App mode (--app) with full offline IndexedDB caching & sync.
   (Note for Windows 7 / 8: use Chrome 109 or Microsoft Edge 109, the final Chromium release for Win 7/8.)

------------------------------------------------------------------------
SCENARIO B — Main Office Server PC (Windows 10 / 11 Pro recommended; Win 7/8 note below)
------------------------------------------------------------------------
1. Extract the full `SmartGestion-v1.0.0-Full-Server-And-Client.zip` folder (e.g. `C:\SmartGestion`).
2. Install PostgreSQL 16 and Python 3.12 (note: on Windows 7 SP1 / 8.1, Python 3.8 is the last official Python installer, so Windows 10/11 is strongly recommended for the Central Server, while Windows 7/8 PCs work seamlessly as Client workstations).
3. Copy `.env.example` to `.env` and configure `DATABASE_URL` and `SECRET_KEY`.
4. Run once in `backend\`:
   python -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   .venv\Scripts\alembic upgrade head
5. Double-click `SmartGestion.exe` in the root folder:
   - It automatically starts the FastAPI + built Frontend server in the background (with zero console window) and opens the SMART GESTION Desktop App window!
