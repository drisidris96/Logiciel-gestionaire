# SMART GESTION — System Architecture & API Specification

**Project:** SMART GESTION — Multi-Activity Offline-First Business Management System  
**Primary Platforms:** Windows (Central Local Server + Desktop Client) & Android (Installable PWA Client)  
**Default Currency:** Algerian Dinar (`DZD` / `دج`)  
**Default Timezone & Locale:** `Africa/Algiers`, Arabic (`ar`, RTL) with French (`fr`, LTR) and English (`en`, LTR)

---

## 1. High-Level Architectural Vision

SMART GESTION is engineered as a **Local-First, Modular Multi-Tenant Enterprise Resource Planning (ERP) & Point-of-Sale (POS) System**. Unlike cloud-dependent SaaS products that fail when WAN/internet connectivity drops, SMART GESTION treats a designated **Windows PC on the local network** as the authoritative transactional hub while empowering desktop workstations and Android smartphones/tablets to connect over local Wi-Fi/Ethernet LAN—and remain operational during temporary Wi-Fi drops via IndexedDB caching and an idempotent offline sync queue.

```mermaid
flowchart TB
    subgraph LAN["Local Area Network / Wi-Fi Router (Works with Zero Internet)"]
        subgraph WinHost["Windows Central Server Host (e.g., 192.168.1.10 / smart-gestion.local)"]
            Proxy["Local TLS Gateway / Uvicorn HTTPS (:8443)"]
            API["FastAPI REST Backend (/api/v1)"]
            DB[("PostgreSQL 16 Central Database")]
            Backup["Local Backup Engine (Disk / USB / External HDD)"]
            PrintBridge["Windows Local Print Spooler (A4 / 80mm / 58mm / Label)"]
            Proxy --> API
            API --> DB
            API --> Backup
            API --> PrintBridge
        end

        subgraph Clients["Connected LAN Workstations & Mobile Devices"]
            WinPOS["Windows Cashier / Admin Browser or Installed PWA"]
            AndroidPOS["Android Tablet / Smartphone Installed PWA"]
            USBScan["USB / Bluetooth HID Barcode Scanner"]
            CamScan["Android Camera Barcode Scanner"]
            IDB[("Browser IndexedDB Cache & Offline Sync Queue")]
        end

        USBScan --> WinPOS
        USBScan --> AndroidPOS
        CamScan --> AndroidPOS
        WinPOS <-->|"HTTPS REST + Idempotent Sync"| Proxy
        AndroidPOS <-->|"HTTPS REST + Idempotent Sync"| Proxy
        AndroidPOS <--> IDB
        WinPOS <--> IDB
    end
```

---

## 2. Core Architectural Principles

1. **Zero Cloud Dependency:** Authentication, authorization, database persistence, PDF/Excel generation, barcode generation, printing, and backups execute 100% locally inside the customer's premises.
2. **Distinction Between LAN and WAN:** Internet loss (`WAN down`) has **zero impact** on LAN communication (`192.168.x.x` / `10.x.x.x`). All fonts, icons, localization dictionaries, and PWA assets are bundled locally—never fetched from external CDNs at runtime in production.
3. **Strict Financial Precision:** All monetary amounts, tax rates, quantities, and exchange rates use exact fixed-point types (`NUMERIC(18, 2)` for monetary totals and `NUMERIC(18, 4)` for unit prices/quantities in PostgreSQL; `decimal.Decimal` in Python/Pydantic; string-backed decimal formatting in TypeScript). Floating-point types (`FLOAT`, `REAL`, `DOUBLE PRECISION`) are strictly prohibited in financial logic.
4. **Immutable Financial & Inventory Ledgers:**
   - Inventory levels in `inventory` are always backed by an append-only `stock_movements` ledger.
   - Finalized sales, purchases, payments, and cash register sessions cannot be silently deleted or overwritten; corrections require authorized reversal/return/adjustment records linked to the original transaction and logged in `audit_logs`.
5. **Multi-Organization, Multi-Branch & Modular Business Activities:**
   - Every operational table carries `organization_id` (strict tenant isolation) and, where applicable, `branch_id`.
   - Administrators dynamically activate or deactivate functional modules (`pos`, `inventory`, `barcodes`, `purchases`, `accounting`, `cash_register`, `travel_agency`, `documents`) and business activities (`retail`, `wholesale`, `clothing`, `supermarket`, `services`, `travel_agency`, `distribution`, `administration`) without code modifications.

---

## 3. Complete Project Folder Structure

```text
smart-gestion/
├── README.md                          # Setup, architecture overview, and run commands
├── DEVELOPMENT_LOG.md                 # Phase-by-phase engineering & verification log
├── docker-compose.yml                 # PostgreSQL 16 + Backend + Frontend orchestration
├── .env.example                       # Environment template
├── docs/
│   ├── ARCHITECTURE.md                # System, API, security, risks, and offline design
│   ├── DATABASE_ERD.md                # Full normalized relational schema & ERD
│   ├── HARDWARE_AND_LAN.md            # Windows/Android LAN, barcode scanners & printers
│   └── ROADMAP.md                     # 10-Phase execution & verification roadmap
├── deploy/
│   └── windows/
│       ├── start-server.bat           # Windows local server startup script
│       └── configure-lan-firewall.ps1 # Windows Defender Private LAN firewall rule script
├── backend/
│   ├── pyproject.toml                 # Python dependencies & pytest configuration
│   ├── requirements.txt               # Pinned runtime & test dependencies
│   ├── alembic.ini                    # Alembic migration configuration
│   ├── alembic/
│   │   ├── env.py                     # SQLAlchemy 2.0 metadata & migration runner
│   │   └── versions/
│   │       └── 0001_initial_schema.py # Complete normalized initial database migration
│   ├── app/
│   │   ├── main.py                    # FastAPI app factory, CORS, lifespan, routers
│   │   ├── core/
│   │   │   ├── config.py              # Environment settings (Africa/Algiers, DZD, JWT)
│   │   │   ├── database.py            # SQLAlchemy engine & transactional session dependency
│   │   │   └── security.py            # Password hashing (bcrypt) & JWT token lifecycle
│   │   ├── models/
│   │   │   ├── __init__.py            # Unified metadata registry for Alembic
│   │   │   ├── base.py                # UUID PK, timestamps, tenant mixin, Decimal helpers
│   │   │   ├── organization.py        # organizations, branches, business_activities, settings, custom_fields
│   │   │   ├── user.py                # users, roles, permissions, role_permissions, user_roles, audit_logs
│   │   │   ├── catalog.py             # currencies, units, item_categories, items, item_barcodes
│   │   │   ├── partners.py            # customers, suppliers
│   │   │   ├── inventory.py           # warehouses, inventory, stock_movements
│   │   │   ├── transactions.py        # sales, sale_items, purchases, purchase_items, payments, expenses
│   │   │   ├── cash.py                # cash_registers, cash_sessions, cash_transactions
│   │   │   └── operations.py          # documents, travel_files, sync_operations, backups
│   │   ├── schemas/
│   │   │   ├── auth.py                # Login, Token, UserProfile, LanguagePreference DTOs
│   │   │   ├── dashboard.py           # Dashboard KPIs, chart series, filters DTOs
│   │   │   ├── health.py              # System & DB health check DTOs
│   │   │   └── settings.py            # Organization, regional, branding & module toggle DTOs
│   │   ├── api/
│   │   │   ├── deps.py                # Current user, tenant isolation & RBAC permission guards
│   │   │   └── v1/
│   │   │       ├── router.py          # Master /api/v1 router
│   │   │       ├── health.py          # GET /api/v1/health
│   │   │       ├── auth.py            # POST /login, GET /me, PATCH /preferences
│   │   │       ├── dashboard.py       # GET /summary (date, branch, activity, user filters)
│   │   │       └── settings.py        # GET & PUT /organization
│   │   └── db/
│   │       └── seed.py                # Idempotent bootstrapper (DZD, 8 roles, demo org, admin)
│   └── tests/
│       ├── conftest.py                # Isolated database test fixtures
│       └── test_phase1_api.py         # Automated Phase 1 backend & schema test suite
└── frontend/
    ├── package.json                   # React 19, TypeScript, Vite, Tailwind CSS v4, Vitest
    ├── vite.config.ts                 # Vite + Tailwind v4 + API proxy + PWA asset config
    ├── index.html                     # RTL-default (lang="ar" dir="rtl") PWA entry point
    ├── public/
    │   ├── manifest.webmanifest       # Installable Android/Windows PWA manifest
    │   ├── sw.js                      # Offline-first App Shell Service Worker
    │   └── icons/                     # Local SVG/PNG app icons
    └── src/
        ├── main.tsx                   # App bootstrap & Service Worker registration
        ├── App.tsx                    # Auth gate, RTL/LTR shell, navigation & page router
        ├── index.css                  # Tailwind CSS v4 @theme tokens, light/dark & RTL typography
        ├── i18n/
        │   ├── index.tsx              # React Localization Context (instant ar/fr/en + RTL/LTR)
        │   └── locales/
        │       ├── ar.json            # Complete Arabic dictionary (Default, RTL)
        │       ├── fr.json            # Complete French dictionary (LTR)
        │       └── en.json            # Complete English dictionary (LTR)
        ├── lib/
        │   ├── api.ts                 # Typed REST client with offline fallback & JWT headers
        │   ├── format.ts              # DZD currency, Africa/Algiers date & number formatters
        │   └── offlineDb.ts           # IndexedDB storage for cached snapshots & sync queue
        ├── types/
        │   └── index.ts               # Shared TypeScript interfaces
        ├── components/
        │   ├── Sidebar.tsx            # Modular RTL/LTR sidebar & mobile drawer
        │   └── Topbar.tsx             # Branch filter, LAN indicator, instant language & theme controls
        ├── pages/
        │   ├── LoginPage.tsx          # Multilingual login with live LAN/DB health monitor
        │   ├── DashboardPage.tsx      # 15-metric executive dashboard with charts & filters
        │   ├── SettingsPage.tsx       # Company identity, DZD regional config, brand colors & modules
        │   └── ModulePreviewPage.tsx  # Structured specification & phase status view for Phase 2-8 modules
        └── __tests__/
            └── app.test.tsx           # Automated i18n, RTL/LTR, currency & UI tests
```

---

## 4. REST API Architecture (`/api/v1`)

All endpoints live under `/api/v1`, accept/return UTF-8 JSON, serialize monetary `Decimal` fields cleanly without IEEE-754 float drift, and enforce tenant isolation (`organization_id` derived from the authenticated user's JWT claims unless Super Admin explicitly switches context).

### 4.1 API Standards & Cross-Cutting Concerns
- **Authentication:** `Authorization: Bearer <access_token>` (signed JWT with `sub`, `org_id`, `branch_id`, `roles`, `jti`, `exp`).
- **Localization Header:** `Accept-Language: ar | fr | en` for server-generated validation messages and PDF/Excel documents.
- **Idempotency & Offline Sync:** Mutating offline-capable endpoints (`POST /sales`, `POST /payments`, `POST /sync/batch`) require `X-Idempotency-Key: <client_uuid>` stored in `sync_operations` with a unique constraint `(organization_id, idempotency_key)` to guarantee **at-most-once** execution even when a mobile tablet retries over flaky Wi-Fi.
- **Concurrency Control:**
  - Stock deductions execute inside an atomic PostgreSQL transaction acquiring row-level locks (`SELECT quantity_on_hand FROM inventory WHERE warehouse_id = :w AND item_id = :i FOR UPDATE` ordered deterministically by `item_id` to prevent deadlocks).
  - Mutable master records (`items`, `customers`, `suppliers`, `settings`) carry `version_number` for optimistic concurrency detection.

### 4.2 Complete API Domain Map Across Phases

| Domain | Base Prefix | Primary Responsibilities | Target Phase |
| :--- | :--- | :--- | :---: |
| **System Health** | `/api/v1/health` | Server uptime, PostgreSQL probe, LAN sync readiness, version | **Phase 1 (Live)** |
| **Auth & Profile** | `/api/v1/auth` | Login, token verification, instant language preference update, login history | **Phase 1–2 (Core Live)** |
| **Organizations & Settings** | `/api/v1/settings` | Company profile, logo, regional/DZD format, brand colors, active modules, branches | **Phase 1–2 (Core Live)** |
| **Dashboard Analytics** | `/api/v1/dashboard` | Filtered KPIs (sales, purchases, revenue, profit, debts, stock alerts, charts) | **Phase 1–2 (Core Live)** |
| **Users & RBAC** | `/api/v1/users`, `/api/v1/roles` | Employee CRUD, 8 default roles, module/branch permissions, audit log viewer | Phase 2 |
| **Catalog & Barcodes** | `/api/v1/items`, `/api/v1/barcodes` | Products/services/packages, multilingual names, EAN-13/Code128 generation & label PDF | Phase 3 |
| **POS & Cash Register** | `/api/v1/pos`, `/api/v1/cash-sessions` | High-speed checkout, split/credit payments, returns, cashier session reconciliation | Phase 4 |
| **Inventory & Purchases** | `/api/v1/warehouses`, `/api/v1/purchases` | Multi-warehouse stock ledger, transfers, physical counts, POs, supplier invoices | Phase 5 |
| **Partners & Accounting** | `/api/v1/customers`, `/api/v1/suppliers`, `/api/v1/accounting` | Customer/supplier statements, credit limits, expenses, bank/cash transfers, P&L | Phase 6 |
| **Tourism & Templates** | `/api/v1/travel`, `/api/v1/documents` | Travel files, passports/visas, Hajj/Umrah bookings, custom A4/80mm/58mm templates | Phase 7 |
| **Offline Sync & Backups** | `/api/v1/sync`, `/api/v1/backups` | Delta catalog pull, idempotent offline queue replay, encrypted local/USB backup & restore | Phase 8–10 |

---

## 5. Technical Risks & Engineering Mitigations

| # | Technical Risk | Impact if Unaddressed | Engineering Mitigation |
| :- | :--- | :--- | :--- |
| **R1** | **Concurrent POS Stock Race Conditions** (Two cashiers sell the last 2 units simultaneously) | Negative or corrupted stock totals | Deterministic `SELECT ... FOR UPDATE` row locks on `inventory` inside a single ACID database transaction + append-only `stock_movements` ledger check. |
| **R2** | **Android Chrome Camera & Service Worker Require HTTPS (`Secure Context`)** on non-localhost LAN IPs (`192.168.x.x`) | Android PWA installation, offline Service Worker, and camera barcode scanning blocked by browser security | Generate a local Root CA + LAN SAN certificate (`mkcert` / local TLS generator script) bound to `https://<LAN-IP>:8443` and `https://smart-gestion.local:8443`; install root CA once on Android devices. |
| **R3** | **Floating-Point Rounding Errors in DZD Accounting** | Centime discrepancies across tax, discount, and partial payment splits | Enforce `NUMERIC(18, 2)` / `NUMERIC(18, 4)` in PostgreSQL, `Decimal` with `ROUND_HALF_UP` in Python, and exact decimal arithmetic in TypeScript. |
| **R4** | **Duplicate Transactions During Flaky Wi-Fi Reconnection** | Double-charging a customer or deducting stock twice | Client generates UUIDv4/v7 `idempotency_key` before queuing in IndexedDB; PostgreSQL enforces `UNIQUE (organization_id, idempotency_key)` on `sync_operations` and `sales`. |
| **R5** | **Arabic RTL Shaping & Thermal Printer Encoding Issues** | Disconnected or reversed Arabic glyphs on PDFs and 80mm/58mm thermal receipts | Use browser/HTML `@media print` templates with embedded local Arabic fonts (`Cairo` / `Noto Naskh Arabic`) and HarfBuzz/reshaped raster/PDF rendering for raw thermal printing. |
| **R6** | **Router DHCP Reassigning Windows Server LAN IP** | Android tablets lose connection to the server bookmark | Configure router DHCP reservation / Windows static LAN IP + local mDNS hostname (`smart-gestion.local`) + editable Server URL on the PWA login screen. |
| **R7** | **Hardware Failure on Single Windows Host** | Total loss of business records | Automated daily verified `pg_dump` backups written to both local secondary drive and removable USB / external HDD with SHA-256 checksum verification and optional AES-256 encryption. |

---

## 6. Offline Operation Capabilities & Honest Limitations

SMART GESTION distinguishes clearly between **Scenario A (Internet / WAN Disconnected)** and **Scenario B (Client Device Disconnected from Local Wi-Fi / LAN)**:

### Scenario A: Internet Is Down, Local Wi-Fi/LAN Is Up (100% Capability)
- **Zero Degradation:** Every Windows workstation and Android device connected to the local Wi-Fi router communicates directly with the Windows Central Server over local LAN IP.
- Live multi-user POS, real-time stock locking, customer credit limit checks, barcode generation, A4/thermal printing, user management, and backups work at **100% full capability** indefinitely without internet.

### Scenario B: Android Tablet Temporarily Walks Out of Local Wi-Fi Coverage (Edge-Offline Mode)
- **What Works Offline on the Device:**
  - Opening the installed Android PWA (cached via Service Worker).
  - Browsing cached product catalog, prices, barcodes, and customer directory from **IndexedDB**.
  - Scanning barcodes (via Bluetooth HID scanner or Android Camera) and building/queuing offline POS sales in the local IndexedDB `sync_queue`.
- **Honest Physical Limitations While Disconnected from LAN:**
  1. **Cross-Terminal Stock Contention:** While disconnected from the LAN server, an Android tablet relies on its last-synced stock snapshot. If two offline devices oversell the same scarce item simultaneously, the server flags a `STOCK_SHORTFALL_CONFLICT` alert during sync reconciliation (configurable per organization: allow negative backorder with manager alert vs. hold for supervisor review).
  2. **Live Credit Limit Enforcement:** Real-time credit consumption made on *other* registers after the tablet went offline cannot be seen until Wi-Fi reconnects.
  3. **Centralized Actions Requiring the Server:** Creating users/roles, restoring database backups, closing/reconciling shared branch accounting periods, and printing directly to server-attached USB printers require active LAN connectivity to the Windows Server.
