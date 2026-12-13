# SMART GESTION — Backup & Disaster Recovery Guide (v1.0.0)

## 1. Backup Architecture
- **Engine:** Native PostgreSQL 16 `pg_dump --clean --if-exists --no-owner --no-acl` compressed with `gzip` and encrypted with **Fernet (AES-128-CBC + HMAC-SHA256)** using PBKDF2-HMAC-SHA256 key derivation.
- **Integrity Metadata:** Every `.sgbak.enc` archive is paired with a `.meta.json` SHA-256 digest verified prior to any decryption or restoration.

---

## 2. Manual & USB Backup
1. Log in as an Administrator (`backups.manage` permission) and open **Backup & Restore** (`BackupsPage`).
2. Enter an optional label (e.g. `monthly-closing`) and optional custom passphrase, then click **Create encrypted backup**.
3. Click **Verify** to confirm SHA-256 checksum, decryption, and decompressed SQL byte size.
4. Click **USB Download** to save a copy onto an external USB flash drive or external HDD stored off-site.

---

## 3. Automated Daily Scheduled Backups (Windows Task Scheduler)
1. Set a dedicated backup account password in a machine-level Windows environment variable (`SG_BACKUP_PASSWORD`), never inside client files.
2. Register `C:\SmartGestion\deploy\windows\scheduled-backup.ps1` in Windows Task Scheduler (e.g. daily at `22:00`):
   ```powershell
   powershell.exe -ExecutionPolicy Bypass -File "C:\SmartGestion\deploy\windows\scheduled-backup.ps1" -UsbPath "E:\SMART_GESTION_BACKUPS" -RetentionCount 14
   ```
   The script creates a fresh encrypted archive via `POST /api/v1/backups/create`, verifies its checksum via `/verify`, copies it to `E:\SMART_GESTION_BACKUPS`, and prunes archives older than the retention count.

---

## 4. Database Restoration Procedure
1. **Pause Active Cashier Terminals:** Notify client workstations before executing a live database restore.
2. **Run a Dry-Run First:** In **Backup & Restore**, click **Restore** on the target `.sgbak.enc` archive, keep **Dry-run only** checked, enter the passphrase (if one was used at creation), and click **Execute restore**. Confirm `Dry-run restore succeeded`.
3. **Execute Live Restore:** Open **Restore** again, uncheck **Dry-run only**, and click **Execute restore**.
   - The server disposes active SQLAlchemy pooled connections, runs `psql --set ON_ERROR_STOP=1` with the decrypted `--clean --if-exists` SQL dump, verifies zero SQL errors, and records `backups.restore_completed` in `AuditLog`.

---

## 5. Automatic Startup & Power-Failure Recovery
- Run `deploy\windows\install-server-service.ps1` once as Administrator on the Main Office PC.
- Windows Task Scheduler starts `SMART_GESTION_Server` (`start-prod-https.bat`) automatically at boot (`SYSTEM` account) and restarts it up to 5 times (`1 minute` interval) if a process crash occurs.
- PostgreSQL 16 Windows service (`postgresql-x64-16`) is crash-safe via Write-Ahead Logging (WAL) and recovers uncommitted transactions automatically after power loss.
