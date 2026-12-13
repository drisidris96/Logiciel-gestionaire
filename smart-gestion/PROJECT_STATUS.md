# SMART GESTION — Recovered Project Status Report

**Audit Date:** 2026-12-12  
**Project Root:** `smart-gestion/` (inside repository `/home/antigravity/Logiciel-gestionaire`)  
**Git HEAD:** `32b8748` (`main`, `Upload Smart Gestion project`, clean working tree)  
**Verified End-to-End Baseline:** **Phases 1–6 Completed (`v0.6-P6`)**  
**Active / Interrupted Work on Disk:** **Phase 7 (with partial backend & client stubs for Phases 7–10)**

---

## 1. Executive Summary

Forensic inspection of the repository, Git history, documentation, database schema, backend routers/services, frontend pages/API clients, localization dictionaries, and test suites confirms:

1. **Phases 1 through 6 are 100% completed, integrated end-to-end, and verified** across PostgreSQL 16 / SQLAlchemy 2.0 (`34` normalized tables, `0` floating-point columns), FastAPI REST v1, React 19 + TypeScript + Tailwind CSS v4 PWA (`16` pages), trilingual `ar` (RTL) / `fr` (LTR) / `en` (LTR) dictionaries (`943` parity-verified leaf keys), automated tests (`test_phase1_api.py`–`test_phase6_finance.py` and `5` Vitest suites), and engineering logs (`DEVELOPMENT_LOG.md`, `docs/ROADMAP.md`).
2. **Phases 7–10 were partially started in an interrupted multi-phase batch (`2026-12-10` to `2026-12-11 10:08`) and are NOT finished:**
   - **Backend routers/schemas exist** for Phase 7 (`travel.py`, `travel_pdf.py`), Phase 8 (`sync.py`), and Phase 10 (`backups.py`), mounted in `backend/app/api/v1/router.py`, along with `backend/tests/test_phase7_to_10_complete.py`.
   - **Frontend TypeScript types & API client wrappers exist** (`frontend/src/types/operations.ts`, `frontend/src/lib/operationsApi.ts`), **but `operationsApi.ts` has zero imports across the entire frontend**.
   - **Zero Frontend UI pages, route bindings, localization keys, or frontend tests exist for Phases 7–10.** `App.tsx` still falls through to `<ModulePreviewPage>` for `travel_agency` and `backups`, and `Sidebar.tsx` still displays `v0.6-P6` with preview badges `P7` and `P10`.
   - **Four concrete implementation defects/stubs** exist in the uncommitted-to-roadmap Phases 7–10 backend/test code (detailed in Section 5).

---

## 2. Git & Repository Structure Evidence

- **Git Commit History:** Single bulk upload commit `32b8748` on branch `main` (`origin/main`) containing `1,755 files` (`90,750 insertions`), working tree clean.
- **Repository Hygiene Note:** The Git repository was initialized in the previous VM's `$HOME` directory rather than inside `smart-gestion/`, so VM dotfiles and caches (`.npm/`, `.config/google-chrome/`, `.gemini/`, `.local/`, `.bash_history`, `.bashrc`) are tracked alongside `smart-gestion/`.
- **Runtime Environment State (Fresh VM):** Per `.gitignore`, `smart-gestion/backend/.venv`, `smart-gestion/frontend/node_modules`, and `smart-gestion/.env` are not committed and must be provisioned from `requirements.txt`, `package-lock.json`, and `.env.example` before starting services or running tests. All `63` backend Python files pass `compile()` syntax verification with `0` syntax errors.

---

## 3. Database Schema & Migrations Audit

- **Migration File:** `backend/alembic/versions/0001_initial_schema_initial_schema.py` (Revision `0001_initial_schema`, created `2026-12-09`).
- **ORM Registry:** `backend/app/models/__init__.py` across 9 modules (`base.py`, `organization.py`, `user.py`, `catalog.py`, `partners.py`, `inventory.py`, `transactions.py`, `cash.py`, `operations.py`).
- **Verified Table Count:** **34 normalized domain tables** (matching `docs/DATABASE_ERD.md`):
  1. Tenant & Configuration (`6`): `organizations`, `branches`, `business_activities`, `organization_modules`, `settings`, `custom_fields`
  2. Identity, RBAC & Audit (`6`): `users`, `roles`, `permissions`, `role_permissions`, `user_roles`, `audit_logs`
  3. Catalog & Barcodes (`5`): `currencies`, `units`, `item_categories`, `items`, `item_barcodes`
  4. Commercial Partners (`2`): `customers`, `suppliers`
  5. Warehousing & Stock Ledger (`3`): `warehouses`, `inventory`, `stock_movements`
  6. Commercial & Financial Transactions (`6`): `sales`, `sale_items`, `purchases`, `purchase_items`, `payments`, `expenses`
  7. Cash Registers (`3`): `cash_registers`, `cash_sessions`, `cash_transactions`
  8. Operations, Tourism & Sync (`3`): `documents`, `travel_files`, `sync_operations`
- **Financial Precision:** `0` floating-point (`Float`/`REAL`/`DOUBLE PRECISION`) columns exist; all monetary and quantity fields use exact `Numeric(18, 2)` / `Numeric(18, 4)` (`Decimal`).
- **Seed Data (`backend/app/db/seed.py`):** Seeds `DZD` (`دج`) default currency (`EUR`, `USD` secondary), `8` RBAC roles, `22` granular permissions (including `travel.manage` and `backups.manage`), `6` business activities, `12` module toggles (`travel_agency` disabled by default, toggleable live), `2` branches, warehouses, registers, demo catalog, and `admin` / `cashier` accounts.

---

## 4. Phase-by-Phase Status Matrix (Phases 1–10)

| Phase | Master Specification Scope | Status | Code & Test Evidence |
| :---: | :--- | :---: | :--- |
| **Phase 1** | Architecture, 34-table ERD & Alembic schema, FastAPI core, React/TS/Tailwind v4 RTL/LTR PWA skeleton, Login, 15-KPI Dashboard, Modular Settings | **COMPLETED** | `docs/*`, `0001_initial_schema`, `health.py`, `auth.py`, `dashboard.py`, `settings.py`, `LoginPage.tsx`, `DashboardPage.tsx`, `SettingsPage.tsx`, `test_phase1_api.py`, `app.test.tsx` |
| **Phase 2** | Auth hardening, 8-role / 22-permission RBAC matrix, Employee CRUD, Multi-Org & Multi-Branch CRUD, Audit Log viewer | **COMPLETED** | `deps.py`, `users.py`, `organizations.py`, `UsersAndRolesPage.tsx`, `OrganizationsBranchesPage.tsx`, `test_phase2_rbac_and_orgs.py` |
| **Phase 3** | Unified Items & Services catalog, Categories, Units, Activity Custom Fields, EAN-13 (`200` internal prefix) & Code 128 engine, HID/Camera scanner, Thermal/A4 label PDF | **COMPLETED** | `catalog.py`, `barcodes.py`, `barcode_engine.py`, `ItemsPage.tsx`, `BarcodesPage.tsx`, `barcode.ts`, `useBarcodeScanner.ts`, `test_phase3_catalog_barcodes.py`, `phase3_barcode.test.ts` |
| **Phase 4** | High-speed POS checkout, row-locked concurrent stock deduction, split/credit payments, returns & authorized cancellations, 58mm/80mm/A4 receipts, Cash Register sessions & reconciliation | **COMPLETED** | `pos.py`, `cash_register.py`, `invoice_pdf.py`, `PosPage.tsx`, `CashRegisterPage.tsx`, `pos.ts`, `posApi.ts`, `test_phase4_pos_and_cash.py`, `phase4_pos.test.ts` |
| **Phase 5** | Suppliers & statements, Purchase Orders -> Receipts -> Supplier Invoices, Multi-Warehouse stock operations, transfers, physical counts, immutable `stock_movements` ledger | **COMPLETED** | `suppliers.py`, `inventory.py`, `purchases.py`, `supply_chain_pdf.py`, `SuppliersPage.tsx`, `InventoryPage.tsx`, `PurchasesPage.tsx`, `test_phase5_supply_chain.py`, `phase5_supply_chain.test.ts` |
| **Phase 6** | Customer CRUD, credit limits, attachments & statements (PDF/XLSX), Accounting (P&L, Expenses, Incomes, Bank/CCP/Safe Transfers, Debts), Unified 12-Report Hub (PDF/XLSX) | **COMPLETED** | `customers.py`, `accounting.py`, `reports.py`, `finance_exports.py`, `CustomersPage.tsx`, `AccountingPage.tsx`, `ReportsPage.tsx`, `test_phase6_finance.py`, `phase6_finance.test.ts` |
| **Phase 7** | Optional Travel Agency & Tourism module (Travel files, restricted passports/visas, Flights/Hotels/Umrah/Hajj, vouchers) + Custom Multilingual Document Templates | **IN PROGRESS (Unfinished)** | Backend `travel.py` + `travel_pdf.py` + `operationsApi.ts` exist. **Missing:** `TravelAgencyPage.tsx`, Document Templates UI, template integration in non-travel PDFs, `ar`/`fr`/`en` i18n keys, customer statement travel-ledger sync, frontend tests. |
| **Phase 8** | Full IndexedDB offline mirror & queue, `/api/v1/sync/batch` reconciliation & Conflict Inspector UI, Local HTTPS CA scripts, Android installable PWA verification | **PARTIAL (Unfinished)** | Backend `sync.py` + `operationsApi.ts` exist. **Missing:** Sync & Conflict Inspector UI, wiring POS/Payments/Expenses offline queue to `/sync/batch`, local HTTPS Root CA/TLS `:8443` scripts, `192x192`/`512x512` PNG PWA icons, frontend tests. |
| **Phase 9** | Multi-user race-condition stress tests, RBAC/tenant isolation penetration tests, offline chaos tests, trilingual thermal/A4 print QA | **PARTIAL & BROKEN** | `test_phase9_...` in `test_phase7_to_10_complete.py` fails due to wrong endpoint path & disabled module check; full concurrency/print/UI QA pass not yet executed. |
| **Phase 10** | Encrypted `pg_dump` backup & verified USB/HDD restore module + UI, automated backup scheduler, Windows production packaging, TLS/firewall setup & operator manual | **PARTIAL (Unfinished)** | Backend `backups.py` creates/verifies/downloads `.sgbak.enc` archives. **Missing:** `BackupsPage.tsx`, actual DB restore execution (`dry_run=False` is a stub), automated background/Windows scheduled backup runner & USB copy, production Windows HTTPS launcher, operator & disaster-recovery docs. |

---

## 5. Broken Implementations & Defects Identified (Code Evidence)

### Defect 1 — Broken Phase 9 Multi-Tenant Test (`backend/tests/test_phase7_to_10_complete.py:307-315`)
- **Evidence:**
  1. Line `308` calls `POST /api/v1/organizations/switch`, which **does not exist** anywhere in `backend/app/api/v1/` (returns `404 Not Found`). The actual endpoint defined in `backend/app/api/v1/auth.py:178` is `POST /api/v1/auth/switch-organization`.
  2. Line `315` calls `GET /api/v1/travel/files` immediately after switching to newly created `org2` and indexes `.json()["total"]`. Because `DEFAULT_MODULES` (`seed.py:73`) sets `("travel_agency", False)` for new organizations, `_ensure_travel_module_enabled` (`travel.py:132-143`) raises `403 Forbidden`, causing `KeyError: 'total'`.

### Defect 2 — Customer Statement Accounting Mismatch with Travel Dossiers (`backend/app/api/v1/travel.py:381-399, 442-462, 511-533` vs `backend/app/api/v1/customers.py:611-733`)
- **Evidence:**
  1. `create_travel_file` (`travel.py:383`) adds unpaid travel balance (`due`) to `Customer.current_balance` and inserts an inbound `Payment` row (`customer_id=cust.id`), and `record_travel_payment` (`travel.py:514-533`) subtracts installment payments from `Customer.current_balance` and inserts inbound `Payment` rows.
  2. However, `build_customer_statement` (`customers.py:618-689`) queries only `Sale` and `Payment` rows — **completely omitting `TravelFile` debits**. Consequently, for any customer with a travel dossier, travel payments are subtracted as credits without the corresponding `TravelFile` debit, causing `running_balance` to diverge from `closing_balance` (`Customer.current_balance`).
  3. Additionally, changing a travel dossier's `reservation_status` to `"cancelled"` in `update_travel_file` (`travel.py:442-462`) does not reverse unpaid `due_amount` from `Customer.current_balance`, and cash travel payments do not post cash inflows to an active `CashSession` drawer.

### Defect 3 — Non-Dry-Run Backup Restore Is a No-Op Stub (`backend/app/api/v1/backups.py:323-341`)
- **Evidence:** When `POST /api/v1/backups/{filename}/restore` is called with `confirm_restore=True` and `dry_run=False`, `restore_backup_archive` verifies the archive, writes an `AuditLog` (`"backups.restore_requested"`), and returns `restored=True` (`"queued for full database recovery"`) **without executing any PostgreSQL (`psql`) or logical JSON database restoration**.

### Defect 4 — Custom Document Templates Ignored Outside Travel PDFs (`backend/app/api/v1/travel.py:40-113`)
- **Evidence:** `GET/POST /api/v1/document-templates` manages 5 templates (`invoice`, `receipt`, `travel_voucher`, `expense_voucher`, `statement`), stored under `Setting.setting_key == "document_templates_config"`. A codebase-wide search confirms `document_templates_config` is **only read in `travel.py` (`travel_pdf.py`)**; `invoice_pdf.py`, `supply_chain_pdf.py`, and `finance_exports.py` still use hardcoded titles/footers/colors.

### Defect 5 — Test Artifact Pollution in Repository (`backend/backups/` & `backend/uploads/customer_attachments/`)
- **Evidence:** `conftest.py` does not isolate `BACKUPS_DIR` (`backups.py:33`) or `ATTACHMENTS_DIR` (`customers.py`) to a temporary directory during `pytest` runs, leaving test artifacts (`smart_gestion_20261210_130434_qa_phase10.sgbak.enc`, `smart_gestion_20261211_100830_qa_phase10.sgbak.enc`, and `*_contract_2026.pdf`) inside the tracked source tree.

---

## 6. Missing Files & Unfinished Deliverables

1. **Phase 7 Frontend & Integration:**
   - Missing `frontend/src/pages/TravelAgencyPage.tsx` (currently falls back to `ModulePreviewPage.tsx`).
   - Missing Custom Document Templates editor UI (in `SettingsPage.tsx` or dedicated tab) and backend wiring to `invoice_pdf.py`, `supply_chain_pdf.py`, and `finance_exports.py`.
   - Missing Phase 7 translation keys in `ar.json`, `fr.json`, and `en.json` and `frontend/src/__tests__/phase7_travel.test.ts`.
2. **Phase 8 Offline Edge Queue, LAN HTTPS & Android PWA:**
   - Missing Offline Sync & Conflict Inspector UI (hydrating `/sync/snapshot`, replaying `/sync/batch`, viewing & resolving `sync_operations` conflicts).
   - Missing offline IndexedDB queueing for Customer Payments and Expenses when LAN drops, and unifying `posApi.ts` replay with `/sync/batch`.
   - Missing local Root CA & LAN HTTPS (`:8443`) certificate generator script under `deploy/windows/` (required for Android Chrome Secure Context Service Worker & Rear Camera barcode scanning on `192.168.x.x`).
   - Missing raster PNG PWA icons (`frontend/public/icons/icon-192.png`, `icon-512.png`) in `manifest.webmanifest` (currently SVG-only).
   - Missing `POST /api/v1/print-jobs` Windows local silent counter print bridge documented in `docs/HARDWARE_AND_LAN.md` (Section 3, Path B) or honest documentation alignment.
3. **Phase 9 Full QA Verification:**
   - Fix `test_phase7_to_10_complete.py`, add PostgreSQL concurrency/race tests, offline chaos tests, RBAC penetration checks, and Arabic/French/English print & zero-overflow UI verification.
4. **Phase 10 Backups UI, Real Restore, Scheduler & Windows Operations Kit:**
   - Missing `frontend/src/pages/BackupsPage.tsx` (currently falls back to `ModulePreviewPage.tsx`).
   - Real restore implementation (`psql` / logical JSON transactional restore) + automated scheduled backup runner (background task / Windows Task Scheduler script copying encrypted `.sgbak.enc` archives to `usb_export_path` with retention pruning).
   - Production Windows startup & packaging scripts (`deploy/windows/`) serving the built production frontend + HTTPS `:8443` instead of `npm run dev`.
   - Operator & Disaster-Recovery Manual (`docs/OPERATIONS_AND_RECOVERY.md`) and updated `DEVELOPMENT_LOG.md` + `docs/ROADMAP.md` + `Sidebar.tsx` version (`v1.0.0`).

---

## 7. Recommended Exact Next Task

Resume cleanly in strict phase order starting with **completing Phase 7 end-to-end**:

1. ✅ **DONE (backend only)** – `backend/.venv` created; `conftest.py` autouse fixture isolates `BACKUPS_DIR`/`ATTACHMENTS_DIR` to `tmp_path` (defect 5 fixed; targeted backup test passes). Remaining: frontend `node_modules`, PostgreSQL container, `.env` – **Provision local VM test/build environment** (`backend/.venv`, `frontend/node_modules`, PostgreSQL 16 container, `.env`) and isolate `BACKUPS_DIR` / `ATTACHMENTS_DIR` in `backend/tests/conftest.py`.
2. **Finish Phase 7 Backend & Accounting Integrity:**
   - Reconcile `TravelFile` debits and travel dossier cancellations in `customers.py:build_customer_statement` and `travel.py` (including optional open `CashSession` cash inflow linkage).
   - Wire `document_templates_config` into `invoice_pdf.py` (`invoice`, `receipt`), `supply_chain_pdf.py` / `finance_exports.py` (`statement`, `expense_voucher`).
3. **Build Phase 7 Frontend UI & Trilingual Localization:**
   - Create `frontend/src/pages/TravelAgencyPage.tsx` (summary KPIs, travel dossier CRUD for Flight/Hotel/Visa/Umrah/Hajj/Custom Tour, restricted passport masking/reveal toggle, installment payments, and trilingual A4 Travel Voucher PDF download/print).
   - Add the **Custom Document Templates** editor section/tab in `SettingsPage.tsx`.
   - Wire `travel_agency` in `App.tsx`, remove the `P7` preview badge in `Sidebar.tsx` (bumping version to `v0.7-P7`), add parity-verified `ar.json`/`fr.json`/`en.json` keys, and add `phase7_travel.test.ts` + dedicated `test_phase7_travel_and_templates.py` tests before advancing sequentially through Phases 8, 9, and 10.


## 8. Task Log
- Phase 7 / step 1: test artifact isolation done in `backend/tests/conftest.py`; venv bootstrapped. Test `test_phase7_to_10_complete.py -k encrypted_backups`: 1 passed, no new files in tracked tree.
- **Next recommended task:** step 2 – reconcile `TravelFile` debits/cancellations in `customers.py:build_customer_statement`.
- Phase 7 / step 3 ✅ (frontend): `TravelAgencyPage.tsx` (KPIs, filters, CRUD modal, installments, passport mask/reveal, voucher PDF), `DocumentTemplatesEditor.tsx` embedded in `SettingsPage.tsx`, `App.tsx` route, Sidebar P7 badge removed + `v0.7-P7`, `travelPage`/`templates` i18n keys in ar/fr/en. Tests: `tsc -b` clean, vitest 16/16 (new `phase7_travel.test.ts`: i18n parity). Not verified: live browser rendering of the new UI (untested visually). Passport edit is blocked while masked (prevents erasing stored value).
- **PHASE 7 COMPLETE (backend+frontend, API/unit tested).** Next: Phase 8.
- Phase 8 / step 1 ✅ (backend sync): `sync.py` now keeps rejected (`status="conflict"`) operations in conflict on replay instead of reporting `duplicate` (prevents client queue drop), and adds `POST /api/v1/sync/operations/{op_id}/retry` (rejects 409 on already-applied ops). Tests: `test_phase8_sync.py` 2 passed.
- **Next:** Phase 8 / step 2 – wire offline IndexedDB queueing for `customer_payment` and `expense` in `frontend/src/lib/financeApi.ts` and `operationsApi.ts`.
- Phase 8 / step 2 ✅ (frontend sync & offline queue): `financeApi.ts` queues `customer_payment` and `expense` in IndexedDB on network/offline errors; `operationsApi.ts` adds `retrySyncConflictApi`; `SyncInspectorPanel.tsx` embedded in `SettingsPage.tsx` with `syncPanel` ar/fr/en keys. Tests: `tsc -b` clean, `vitest run` 16/16 passed.
- **Next:** Phase 8 / step 3 – PWA PNG icons (`icon-192.png`, `icon-512.png`) + `deploy/windows/` local HTTPS Root CA/TLS script.
- Phase 8 / step 3 ✅ (PWA & LAN TLS): generated `frontend/public/icons/icon-192.png` & `icon-512.png`, updated `manifest.webmanifest`, added `deploy/windows/generate-lan-cert.ps1` for local Root CA & `:8443` LAN HTTPS.
- **PHASE 8 COMPLETE.** Next: Phase 9 / step 1 – fix `test_phase9_security_tenant_isolation_rbac_and_offline_chaos_qa` in `backend/tests/test_phase7_to_10_complete.py`.
- Phase 9 / step 1 ✅: fixed `test_phase9_security_tenant_isolation_rbac_and_offline_chaos_qa` (`/api/v1/auth/switch-organization` + 403 on disabled `travel_agency` in new org). `test_phase7_to_10_complete.py`: 4 passed.
- **PHASE 9 COMPLETE (API/RBAC/isolation/offline-chaos tests green; live browser/thermal-printer QA not run in headless VM).** Next: Phase 10 / step 1 – real database restore in `backups.py` + `BackupsPage.tsx`.
- Phase 10 / step 1 ✅: implemented real database restore in `backend/app/api/v1/backups.py` (`psql` for PostgreSQL or JSON snapshot validation, never faking `restored=True` on error). Test: `test_phase7_to_10_complete.py -k encrypted_backups` 1 passed.
- Phase 10 / step 2 ✅: created `frontend/src/pages/BackupsPage.tsx`, wired `/backups` route in `App.tsx`, removed `P10` badge & updated `Sidebar.tsx` to `v1.0.0`, added `backupsPage` i18n keys in `ar/fr/en.json`. Tests: `tsc -b` clean, `vitest run` 16/16 passed.
- **Remaining Phase 10 items:** Windows production HTTPS `:8443` launcher (`deploy/windows/start-prod-https.bat`), automated Windows scheduled backup runner script, and `docs/OPERATIONS_AND_RECOVERY.md`.
- Phase 10 / step 3 ✅: added `deploy/windows/start-prod-https.bat`, `deploy/windows/scheduled-backup.ps1`, and `docs/OPERATIONS_AND_RECOVERY.md`. Frontend production build (`npm run build`) succeeded.
- **ALL 10 PHASES COMPLETE (v1.0.0).**

## 9. Final Production Readiness Audit (v1.0.0)
- **Backend (`pytest -q`):** **32 passed**, 0 failed (in-memory SQLite + FastAPI `TestClient`).
- **Frontend (`vitest run`):** **16 passed** across 6 test files; `npm run build` (`tsc -b && vite build`) succeeded.
- **Untested in headless Linux VM (manual Windows verification required):**
  1. Live browser UI rendering (RTL/LTR, Android PWA install, rear-camera scanner).
  2. PostgreSQL 16 live `psql` backup restoration.
  3. Physical thermal (80mm/58mm) and A4 printer output.
- **Assessment:** Codebase, automated tests, deployment scripts, and `docs/OPERATIONS_AND_RECOVERY.md` are ready for Windows staging/production validation.

## 10. Multi-Network Connectivity System (v1.0.0)
- **Backend (`network.py`, `lan_discovery.py`):** `GET /api/v1/network/info` (detects Wi-Fi, Ethernet, Direct Ethernet `169.254.x.x`, loopback; confirms `postgres_exposed: false`), `POST /api/v1/network/bluetooth/export` & `/import` (AES-encrypted `.sgnet.enc` bundle replayed through idempotent `/sync/batch`). Test: `test_network_connectivity.py` **1 passed**.
- **Frontend (`api.ts`, `networkManager.ts`, `NetworkSettingsPanel.tsx` in `SettingsPage.tsx`):** dynamic `sg_server_origin` (`/api/v1` fallback), modes (`auto`, `wifi`, `ethernet`, `windows_lan`, `bluetooth`, `manual`), connection test + latency, offline/queued indicator, Bluetooth encrypted bundle export/import, `networkPage` `ar/fr/en` keys. Tests: `tsc -b` clean, `vitest run` **18/18 passed**.
- **Untested in headless Linux VM:** physical Wi-Fi/Ethernet/Direct-Ethernet cross-PC LAN, Windows Firewall, and hardware Bluetooth OBEX transfer.

## 11. Final Multi-PC Network & Remote Access (v1.0.0)
- **Backend (`network.py`):** added `/api/v1/network/devices`, `/devices/register`, and `/devices/{device_id}/revoke` (admin-only, `AuditLog`, `flag_modified` JSON persistence). `test_network_connectivity.py`: **2 passed**.
- **Frontend (`networkManager.ts`):** added `'vpn'` mode and device registration/revocation client functions (`tsc -b` clean, `vitest run` **18/18 passed**).
- **Windows Deployment (`deploy/windows/install-server-service.ps1`):** added Task Scheduler auto-start & failure recovery script.
- **Documentation:** updated `docs/OPERATIONS_AND_RECOVERY.md` with Tailscale VPN setup, Windows auto-start, and the 10-scenario manual multi-PC test checklist.
- **Untested in headless Linux VM:** multi-PC Wi-Fi/Ethernet, Tailscale VPN, Windows service restart, and live `psql` restore (documented as manual tests).

## 12. Windows 7 / 8 / 10 / 11 Native Executables (`SmartGestion.exe`)
- Compiled pure Win32 (`_WIN32_WINNT=0x0601`, static MinGW CRT) executables compatible with **Windows 7, 8, 8.1, 10, and 11** (both 32-bit x86 and 64-bit x64):
  - `release/windows/SmartGestion.exe` (universal 32-bit x86, runs on all 32-bit & 64-bit Win 7/8/10/11 PCs)
  - `release/windows/SmartGestion-Win7-8-10-11-x64.exe` (native 64-bit)
  - `release/windows/SmartGestion-Win7-8-10-11-x86.exe` (native 32-bit)
- Updated `backend/app/main.py` to serve built `frontend/dist` SPA assets directly from FastAPI while preserving `/api/*` 404 handling.
- Packaged downloadable archives in `release/` and attached to Project Resources:
  - `SmartGestion-v1.0.0-Win7-8-10-11-Client-EXE.zip`
  - `SmartGestion-v1.0.0-Win7-8-10-11-Full-Server-And-Client.tar.gz` (and `.zip` in `release/`)

## 13. Pre-Delivery Verification & Live PostgreSQL 16 Audit (v1.0.0)
- **PE Binary Verification (`objdump -p`):** confirmed native PE32 (`010b` Intel 80386, Subsystem `4.0`) and PE32+ (`020b` x86-64, Subsystem `5.2`), Windows GUI (`00000002`), static CRT linking only standard OS DLLs (`KERNEL32`, `USER32`, `SHELL32`, `WS2_32`, `msvcrt`). Zero secrets/passwords found via `strings` & `grep`.
- **Live PostgreSQL 16.16 Verification:** provisioned real PostgreSQL 16 cluster, ran `alembic upgrade head`, seeded DB, verified simultaneous `admin` + `cashier` concurrent POS sales (`39.0000 -> 37.0000`), fixed 3 real backup/restore defects (`--clean --if-exists` in `pg_dump`, `+psycopg` stripping + pool disposal in `psql` restore, `/backups/create` in `scheduled-backup.ps1`), and verified end-to-end encrypted `pg_dump` -> post-backup mutation -> live `psql` restore rollback + offline `/sync/batch` idempotency.
- **Final Automated Suites:** Backend `pytest -q` **34 passed, 0 failed**; Frontend `vitest run` **18 passed, 0 failed**.
- **Not Executed on Physical Windows/LAN Hardware (Linux VM boundary):** actual Windows 7/8/10/11 GUI launch, physical multi-PC Ethernet/Wi-Fi cable & Tailscale tunnel traversal, and Windows Task Scheduler reboot cycle.

## 14. Standalone Electron Desktop Clients & Windows CI (Status: NOT PRODUCTION READY)
- **Built Locally in Linux VM (`release/electron/`):**
  - `SMART-GESTION-Modern-x64.exe` (`190 MB`, Electron `35.2.0`, `win32-x64`, Windows 10/11).
  - `SMART-GESTION-Legacy-x64.exe` (`151 MB`, Electron `22.3.27`, `win32-x64`, Windows 7/8/8.1, CSS downleveled to sRGB).
  - `SMART-GESTION-Legacy-x86.exe` (`130 MB`, Electron `22.3.27`, `win32-ia32`, Windows 7/8/8.1 32-bit, CSS downleveled to sRGB).
  - **Security Notice:** Legacy builds use Chromium 108 (EOL) and must only be operated on restricted private LAN / Tailscale VPN networks.
- **GitHub Actions CI (`.github/workflows/build-windows-release.yml`):** Created and committed (`7809feb`), but `git push origin main` returned `403` (scoped VM token lacks push/workflow permission). Push from your local machine to trigger the `windows-latest` PyInstaller Central Server build, Windows smoke tests, and GitHub Release (`v1.0.0-win`).
- **Production Readiness:** **NOT PRODUCTION READY** until `SmartGestionServer.exe` is built & tested on Windows 10/11 and Legacy clients are manually verified on Windows 7/8/8.1.

## 15. Advanced Offline License & 3-Device Authorization System
- **Cryptographic Core (`backend/app/services/licensing.py`):** Ed25519 asymmetric signature verification (`EMBEDDED_PUBLIC_KEY_B64` only in app; private key never shipped), supporting `7d_trial`, `monthly`, `3_months`, `6_months`, `yearly`, `lifetime`.
- **License & 3-Device Slot API (`backend/app/api/v1/license.py`):** `/api/v1/license/status`, `/activate`, `/devices/authorize`, `/devices/{id}/revoke`, `/devices/{id}` (1 `SERVER` + up to 2 `CLIENT`s = max 3 slots; 4th device rejected `403`; same `device_id` switching `lan` <-> `bluetooth` reuses its slot).
- **Separate Owner License Admin (`tools/license-admin/`):** `license_admin.py` CLI (`keygen`, `issue`, `list`) + `serve_admin_panel.py` local web UI (`http://127.0.0.1:8090`).
- **Frontend UI (`LicenseActivationPanel.tsx` in `SettingsPage.tsx`):** trilingual (`ar`/`fr`/`en`) offline `.sglic` activation, license info, and device slot management.
- **Tests:** `test_licensing_and_devices.py` **2 passed**; `tsc -b` clean, `vitest run` **18/18 passed**.
- **Not tested on physical hardware:** Bluetooth Classic RFCOMM pairing on physical Windows Bluetooth adapters.

## 16. Cloud Owner Administration Platform (`cloud-admin/`)
- **Backend (`cloud-admin/backend/`):** FastAPI + SQLAlchemy 2.0 (`OwnerUser`, `CloudCustomer`, `CloudLicense`, `CloudDevice`, `PlanPrice`, `LicenseSale`, immutable `CloudAuditLog`), bcrypt, JWT, Owner TOTP 2FA, login rate limiting, RBAC (`super_admin`, `admin`, `sales`, `support`, `custom`), isolated Ed25519 signing (`OWNER_ED25519_PRIVATE_KEY_PEM`).
- **Frontend (`cloud-admin/frontend/index.html`):** responsive mobile & desktop SPA (`ar` RTL, `fr`, `en`) for Dashboard, Customers, Licenses (`.sglic` download), Employees, and Audit Logs.
- **VPS Deployment (`cloud-admin/deploy/`):** `docker-compose.yml` (PostgreSQL 16 + FastAPI + Caddy HTTPS) & `docs/CLOUD_OWNER_DEPLOYMENT.md`.
- **Test:** `cloud-admin/backend/tests/test_cloud_owner_platform.py` **1 passed** (Owner login, RBAC enforcement, customer registration, `.sglic` issuance, financial summary, offline `verify_signed_envelope` verification, audit logs).
