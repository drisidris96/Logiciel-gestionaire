# SMART GESTION — Network Configuration Guide (v1.0.0)

## 1. Central Server Network Architecture
- **Single Authoritative Database:** PostgreSQL 16 runs exclusively on the Main Office PC (`127.0.0.1:5432`) and is **never** exposed directly to the LAN, Wi-Fi, or Internet.
- **API & Web Application Gateway:** All client computers (Windows 7 / 8 / 8.1 / 10 / 11) and Android tablets communicate solely with the FastAPI HTTPS server on port `8443` (`https://<OFFICE_SERVER_IP>:8443`).
- **Simultaneous Multi-User Access:** Multiple cashiers, accountants, and managers work simultaneously on the same PostgreSQL 16 database with row-level transactional integrity and individual user audit logs.

---

## 2. Office Local Network (Ethernet Cable, Switch, or Local Wi-Fi Without Internet)
1. **Assign a Static LAN IP** (or router DHCP reservation) to the Main Office PC, e.g. `192.168.1.100` (subnet `255.255.255.0`).
2. **Direct Ethernet Cable (2 PCs without router):** Set PC 1 (Server) to `192.168.10.1` and PC 2 (Client) to `192.168.10.2` (or use Windows link-local `169.254.x.x`).
3. **Generate Local HTTPS Certificate** on the Main Office PC (PowerShell as Administrator):
   ```powershell
   cd C:\SmartGestion\deploy\windows
   .\generate-lan-cert.ps1 -LanIp 192.168.1.100
   ```
   Copy `deploy\windows\certs\smart-gestion-root-ca.cer` to each client PC and install it into **Trusted Root Certification Authorities** (`certlm.msc`).
4. **Restrict Windows Firewall to Private LAN Only:**
   ```powershell
   .\configure-lan-firewall.ps1
   ```
5. **Configure Client EXE (`smart-gestion-client.ini`):**
   ```ini
   [network]
   server_url=https://192.168.1.100:8443
   ```

---

## 3. Remote Access Over the Internet (Tailscale VPN / WireGuard)
1. Install **Tailscale** (`https://tailscale.com/download`) on the Main Office Server PC and on each authorized remote laptop/PC.
2. Sign in to the same Tailscale tailnet and note the Office Server's Tailscale IP (e.g. `100.85.12.34`).
3. Regenerate the TLS certificate including the Tailscale IP if needed, or set `server_url=https://100.85.12.34:8443` in the remote PC's `smart-gestion-client.ini` (or inside **Settings → Network & Connectivity → VPN / Manual IP**).
4. **No Router Port Forwarding:** Do not open port `8443` or `5432` on your public ISP router. All remote traffic travels inside WireGuard/Tailscale end-to-end encryption.
5. **Device Authorization & Revocation:** Administrators can monitor and revoke remote devices at any time via `/api/v1/network/devices/{device_id}/revoke`.

---

## 4. Offline Operation & Automatic Reconnection Sync
- If Ethernet, Wi-Fi, or Internet drops, client workstations continue operating offline using IndexedDB (`smart_gestion_offline_v1`).
- Offline POS sales, customer payments, and expenses are queued locally with UUID idempotency keys.
- When connectivity returns, the browser `online` listener (`registerAutoReconnectSync`) or **Settings → Offline Sync & Conflict Inspector → Sync queue now** replays `/api/v1/sync/batch` without duplicating transactions.
- **Bluetooth Encrypted Transfer (`.sgnet.enc`):** Where LAN/Wi-Fi is unavailable, export an AES-encrypted `.sgnet.enc` queue bundle in **Settings → Network & Connectivity → Bluetooth**, transfer the file via Windows Bluetooth (`fsquirt.exe`) or USB, and import it on the Main Office PC.
