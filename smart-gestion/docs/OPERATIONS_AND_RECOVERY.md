# SMART GESTION — Operations & Disaster Recovery Manual

## 1. Local LAN HTTPS Setup (`:8443`)
Android Chrome requires a Secure Context (HTTPS) for Service Worker offline caching and rear-camera barcode scanning on `192.168.x.x`:
1. On the Windows server, run `deploy\windows\generate-lan-cert.ps1 -LanIp <SERVER_LAN_IP>` as Administrator.
2. Export/convert `smart-gestion-lan.pfx` to `smart-gestion-lan.crt` and `smart-gestion-lan.key` in `deploy\windows\certs\`.
3. Install `deploy\windows\certs\smart-gestion-root-ca.cer` on client Windows/Android devices as a Trusted Root CA.
4. Launch the server with `deploy\windows\start-prod-https.bat`.

## 2. Offline Sync & Conflict Resolution
- POS sales, customer payments, and expenses created while offline are queued in IndexedDB (`smart_gestion_offline_v1`).
- When LAN connectivity returns, open **Settings → Offline Sync & Conflict Inspector** and click **Sync queue now**.
- Rejected operations (e.g., insufficient stock) remain in `conflict` status and are never dropped silently. An administrator can **Resolve** or **Retry** them after fixing stock/data.

## 3. Encrypted Backups & Disaster Recovery
- Open **Backup & Restore** (`BackupsPage`) to create AES-encrypted `.sgbak.enc` archives, verify SHA-256 checksums, download to USB/HDD, or execute a dry-run/live restore.
- For automated daily backups to USB, register `deploy\windows\scheduled-backup.ps1` in Windows Task Scheduler with `SG_BACKUP_PASSWORD` set.
- **Live Restore:** Always run a **Dry-run** first. Live PostgreSQL restore requires `psql` on `PATH` and `confirm_restore=true`.

## 4. Windows Production Deployment Steps
1. Install **PostgreSQL 16** (with `pg_dump` and `psql` on system `PATH`), **Python 3.12**, and **Node.js 22**.
2. Create `.env` in `smart-gestion/` from `.env.example` with `DATABASE_URL=postgresql+psycopg://...` and a strong `SECRET_KEY`.
3. Create backend venv and run migrations:
   - `cd backend && python -m venv .venv && .venv\Scripts\pip install -r requirements.txt`
   - `.venv\Scripts\alembic upgrade head`
4. Build frontend: `cd frontend && npm ci && npm run build`
5. Generate LAN TLS certificates (`deploy\windows\generate-lan-cert.ps1`) and configure firewall (`deploy\windows\configure-lan-firewall.ps1`).
6. Start production HTTPS server: `deploy\windows\start-prod-https.bat`.

## 5. Manual Verification Checklist (Windows Hardware & Live DB)
1. **Live Browser UI Rendering:**
   - Open `https://<SERVER_LAN_IP>:8443` in Chrome (Desktop & Android).
   - Verify RTL (`ar`), `fr`, and `en` layouts across POS, Travel Agency, Settings (Document Templates & Sync Inspector), and Backups.
   - Verify Android Chrome PWA install prompt and rear-camera barcode scanning.
2. **PostgreSQL 16 Live `psql` Backup Restoration:**
   - Create an encrypted backup in **Backup & Restore** (`engine: postgresql-pg_dump`).
   - Click **Verify**, then **Restore** with **Dry-run** checked.
   - Uncheck **Dry-run**, confirm `confirm_restore=true`, and verify `restored: true` and data integrity.
3. **Physical Thermal (80mm/58mm) & A4 Printer Output:**
   - Print a POS thermal receipt (`80mm` and `58mm`) and an A4 invoice, travel voucher, and customer statement.
   - Verify Arabic glyph shaping, totals, and custom template headers/footers/accent colours on physical paper.

## 6. Multi-Network Connectivity (Wi-Fi, Ethernet, Direct Cable, Windows LAN, Bluetooth)
- **Central Server Architecture:** Only the main Windows PC runs PostgreSQL 16 and FastAPI (`:8443` HTTPS). Client PCs and Android tablets connect to `https://<SERVER_IP>:8443` via **Settings → Network & Connectivity**. PostgreSQL is never exposed to clients.
- **Direct Ethernet / Wi-Fi without Internet:** Connect both PCs via Ethernet cable (link-local `169.254.x.x` or static `192.168.x.x`) or local Wi-Fi router, run `deploy\windows\configure-lan-firewall.ps1` (Private profile only), and test via **Test Connection**.
- **Bluetooth Encrypted Transfer:** Select **Bluetooth** in **Network & Connectivity** to export/import AES-encrypted `.sgnet.enc` offline bundles. Never used as a direct database connection.

## 7. Remote Access via Tailscale VPN (or WireGuard)
- **Architecture:** Install **Tailscale** on the main Windows 11 Pro office server and on each authorized remote Windows PC. PostgreSQL 16 remains bound to `localhost` on the office server and is **never** exposed on Tailscale or public ports.
- **Connection:** Remote PCs connect to `https://<OFFICE_TAILSCALE_IP>:8443` in **Settings → Network & Connectivity** (`vpn` / `manual` mode).
- **Device Authorization & Revocation:** Admins can view registered devices and revoke compromised/lost remote devices via `POST /api/v1/network/devices/{device_id}/revoke` (audited in `AuditLog`).
- **Windows Auto-Start & Recovery:** Run `deploy\windows\install-server-service.ps1` as Administrator to register `SMART_GESTION_Server` at Windows startup with automatic restart on failure.

## 8. Multi-PC & Remote Access Manual Test Checklist
1. Multiple computers on office Wi-Fi without internet (`https://<LAN_IP>:8443`).
2. Multiple computers through Ethernet LAN / Direct Ethernet (`169.254.x.x`).
3. Remote access over Tailscale VPN (`https://<TAILSCALE_IP>:8443`).
4. Remote access after office server restart (`SMART_GESTION_Server` auto-start).
5. Offline transaction creation (POS sale, customer payment, expense in IndexedDB).
6. Automatic/manual synchronization after reconnection (`/api/v1/sync/batch`).
7. Duplicate transaction prevention (idempotency key replay).
8. Concurrent editing and financial conflict handling (`SyncInspectorPanel`).
9. Automated daily backup and live PostgreSQL 16 `psql` database restoration.
10. Individual user authentication, MFA, and remote device revocation.
