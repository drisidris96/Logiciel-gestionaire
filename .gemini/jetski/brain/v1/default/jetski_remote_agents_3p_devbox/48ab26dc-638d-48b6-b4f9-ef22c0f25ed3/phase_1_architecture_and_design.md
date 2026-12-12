# SMART GESTION — Phase 1 Master Architecture & Engineering Blueprint

> [!IMPORTANT]
> **Primary Architecture:** Windows Central Local Server + PostgreSQL 16 + FastAPI REST v1 + Installable React/TypeScript/Tailwind v4 PWA (Windows & Android). Operates **100% offline on local Wi-Fi / Ethernet LAN** with Algerian Dinar (`DZD` / `دج`), `Africa/Algiers` timezone, and Arabic (`RTL`) as default alongside French (`LTR`) and English (`LTR`).

---

## 1. System & Local LAN Architecture

```mermaid
flowchart TB
    subgraph LAN["Local Wi-Fi / Ethernet Network (Zero Internet Required)"]
        subgraph Server["Windows Central Server Host (192.168.1.10 / smart-gestion.local)"]
            TLS["Local HTTPS Endpoint (:8443 / :8000)"]
            API["FastAPI REST v1 (/api/v1)"]
            PG[("PostgreSQL 16 (34 Normalized Tables)")]
            BKP["Verified Local / USB Backup Engine"]
            PRN["Local Windows Print Spooler (A4 / 80mm / 58mm / Labels)"]
            TLS --> API
            API --> PG
            API --> BKP
            API --> PRN
        end

        subgraph Terminals["Connected Windows PCs & Android Smartphones/Tablets"]
            Desktop["Windows Browser / Installed PWA"]
            Android["Android Installed PWA"]
            IDB[("IndexedDB Snapshot Cache & Idempotent Sync Queue")]
            HID["USB / Bluetooth HID Barcode Scanner"]
            Cam["Android Rear Camera Scanner (EAN-13 & Code 128)"]
        end

        HID --> Desktop
        HID --> Android
        Cam --> Android
        Desktop <-->|"REST + JWT + X-Idempotency-Key"| TLS
        Android <-->|"REST + JWT + X-Idempotency-Key"| TLS
        Android <--> IDB
        Desktop <--> IDB
    end
```

Full repository specifications:
- [ARCHITECTURE.md](file:///home/antigravity/smart-gestion/docs/ARCHITECTURE.md)
- [DATABASE_ERD.md](file:///home/antigravity/smart-gestion/docs/DATABASE_ERD.md)
- [HARDWARE_AND_LAN.md](file:///home/antigravity/smart-gestion/docs/HARDWARE_AND_LAN.md)
- [ROADMAP.md](file:///home/antigravity/smart-gestion/docs/ROADMAP.md)

---

## 2. Database Entity-Relationship Design (34 Normalized Tables)

All 34 relational tables are defined in [`backend/app/models/`](file:///home/antigravity/smart-gestion/backend/app/models/__init__.py) and migrated onto PostgreSQL 16 via Alembic ([`0001_initial_schema_initial_schema.py`](file:///home/antigravity/smart-gestion/backend/alembic/versions/0001_initial_schema_initial_schema.py)). Every monetary column uses exact fixed-point `NUMERIC(18, 2)` (`DZD`) and quantities use `NUMERIC(18, 4)` — **zero floating-point columns exist anywhere in the database**.

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ BRANCHES : "has"
    ORGANIZATIONS ||--o{ ORGANIZATION_MODULES : "toggles"
    ORGANIZATIONS ||--o{ USERS : "employs"
    ORGANIZATIONS ||--o{ CUSTOMERS : "serves"
    ORGANIZATIONS ||--o{ SUPPLIERS : "buys_from"
    ORGANIZATIONS ||--o{ ITEMS : "catalogs"
    BUSINESS_ACTIVITIES ||--o{ BRANCHES : "classifies"
    USERS ||--o{ USER_ROLES : "assigned"
    ROLES ||--o{ USER_ROLES : "grants"
    ROLES ||--o{ ROLE_PERMISSIONS : "contains"
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : "defines"
    ITEMS ||--o{ ITEM_BARCODES : "identifies"
    WAREHOUSES ||--o{ INVENTORY : "holds"
    WAREHOUSES ||--o{ STOCK_MOVEMENTS : "logs"
    CASH_REGISTERS ||--o{ CASH_SESSIONS : "opens"
    CASH_SESSIONS ||--o{ CASH_TRANSACTIONS : "records"
    SALES ||--o{ SALE_ITEMS : "contains"
    PURCHASES ||--o{ PURCHASE_ITEMS : "contains"
    CUSTOMERS ||--o{ PAYMENTS : "remits"
    CUSTOMERS ||--o{ TRAVEL_FILES : "books"
    ORGANIZATIONS ||--o{ SYNC_OPERATIONS : "deduplicates"
```

---

## 3. Folder Structure

| Directory / File | Responsibility |
| :--- | :--- |
| [`docker-compose.yml`](file:///home/antigravity/smart-gestion/docker-compose.yml) | Central PostgreSQL 16 container configured for `Africa/Algiers` |
| [`deploy/windows/`](file:///home/antigravity/smart-gestion/deploy/windows/start-server.bat) | Windows server startup batch script & Private LAN firewall PowerShell rule |
| [`backend/app/models/`](file:///home/antigravity/smart-gestion/backend/app/models/__init__.py) | 34 SQLAlchemy 2.0 ORM models (`organizations`, `branches`, `users`, `roles`, `items`, `item_barcodes`, `inventory`, `stock_movements`, `sales`, `purchases`, `cash_sessions`, `travel_files`, `audit_logs`, `sync_operations`, etc.) |
| [`backend/app/api/v1/`](file:///home/antigravity/smart-gestion/backend/app/api/v1/router.py) | Modular FastAPI REST v1 routers (`health`, `auth`, `dashboard`, `settings`) |
| [`backend/app/db/seed.py`](file:///home/antigravity/smart-gestion/backend/app/db/seed.py) | Idempotent seed for `DZD` (`دج`), 8 RBAC roles, 6 business activities, 2 branches, and demo accounts |
| [`frontend/src/i18n/locales/`](file:///home/antigravity/smart-gestion/frontend/src/i18n/locales/ar.json) | Separate localization dictionaries (`ar.json`, `fr.json`, `en.json`) — zero hardcoded UI text |
| [`frontend/src/lib/offlineDb.ts`](file:///home/antigravity/smart-gestion/frontend/src/lib/offlineDb.ts) | IndexedDB snapshot cache and idempotent offline sync queue |
| [`frontend/src/pages/`](file:///home/antigravity/smart-gestion/frontend/src/pages/DashboardPage.tsx) | `LoginPage`, 15-KPI `DashboardPage`, modular `SettingsPage`, and `ModulePreviewPage` |

---

## 4. 10-Phase Development Roadmap

| Phase | Scope | Status |
| :---: | :--- | :---: |
| **1** | Architecture, 34-table DB schema & Alembic migration, FastAPI core, multilingual RTL/LTR React PWA skeleton (Login, 15-KPI Dashboard, Settings) | **Completed** |
| **2** | Full Employee/User CRUD, 8-role permission matrix editor, Organization & Branch CRUD, Audit Log viewer | Next |
| **3** | Unified Items & Services CRUD, Categories/Units, EAN-13 (`200` internal prefix) & Code 128 Barcode generation, scanning & label printing | Planned |
| **4** | High-speed POS interface, row-locked concurrent stock deduction, split/credit payments, receipts, Cash Register sessions & reconciliation | Planned |
| **5** | Purchases, Supplier statements, Multi-warehouse transfers, physical inventory counts & immutable stock movement ledger UI | Planned |
| **6** | Integrated Accounting, Customer/Supplier debts, Expenses, P&L & PDF/Excel financial exports | Planned |
| **7** | Optional Travel Agency & Tourism module (passports/visas, flights, hotels, Umrah/Hajj) + customizable document templates | Planned |
| **8** | Full offline IndexedDB transaction queue, `/api/v1/sync/batch` reconciliation & Android LAN HTTPS PWA packaging | Planned |
| **9** | Multi-user concurrency stress tests, RBAC security tests, offline disconnect/reconnect tests & thermal print QA | Planned |
| **10** | Windows installer/startup scripts, automated/USB encrypted `pg_dump` backup & verified restore documentation | Planned |

---

## 5. Key Technical Risks, Offline Boundaries, LAN & Hardware Protocols

> [!WARNING]
> **Android Chrome Secure Context Requirement on Local Wi-Fi:** Android browsers require `https://` on LAN IPs (`192.168.x.x`) to enable **PWA Service Workers** and **Rear Camera Barcode Scanning (`getUserMedia`)**. SMART GESTION mitigates this by serving local HTTPS (`:8443`) signed by a locally generated Root CA installed once on shop Android devices — zero cloud certificates or internet DNS required.

1. **Concurrent POS Stock Contention:** Mitigated via deterministic `SELECT ... FOR UPDATE` row-level locks on `inventory(warehouse_id, item_id)` inside ACID PostgreSQL transactions backed by append-only `stock_movements`. Services (`track_inventory = FALSE`) never trigger stock movements.
2. **LAN Offline vs. Edge-Device Disconnected:**
   - **Internet Down + Local Wi-Fi Up:** 100% full multi-user capability across Windows and Android devices.
   - **Android Device Out of Wi-Fi Range:** Cached catalog browsing and IndexedDB transaction queuing continue locally; live cross-register stock locking, real-time shared credit-limit checks, user administration, and server-attached USB printing require Wi-Fi reconnection (`X-Idempotency-Key` deduplication in `sync_operations` prevents duplicate sales on retry).
3. **Windows <-> Android Communication:** Windows server binds to static Private LAN IP (`0.0.0.0:8443` / `:8000`) with Windows Firewall opened strictly on the `Private` profile ([`configure-lan-firewall.ps1`](file:///home/antigravity/smart-gestion/deploy/windows/configure-lan-firewall.ps1)). Android devices connect over the same Wi-Fi router and install the standalone PWA.
4. **Barcode Scanners & Printers:**
   - **Scanners:** USB & Bluetooth HID scanners operate via sub-30ms keyboard-wedge burst capture; Android cameras decode `EAN-13` and `Code 128` locally; internal generated EAN-13 codes strictly use GS1 internal prefix `200–299` (never impersonating commercial GS1 prefixes).
   - **Printers:** Dedicated `@page` templates for **A4**, **80mm thermal**, **58mm thermal**, and configurable **barcode sticker sizes** in Arabic (`RTL`), French, or English, paired with a Windows Server local print bridge for one-tap counter thermal printing.


---

## 6. Verified Phase 1 Live Application Screenshot (Arabic RTL + DZD + LAN Active)

![SMART GESTION Phase 1 Executive Dashboard (Arabic RTL, Dark Mode, DZD Currency, Travel Agency Module Dynamically Enabled)](/home/antigravity/.gemini/jetski/brain/v1/default/jetski_remote_agents_3p_devbox/48ab26dc-638d-48b6-b4f9-ef22c0f25ed3/browser_evidence/5ca35ea19e79e8fe786a41f9e8d447b3/final_step_66.png)
