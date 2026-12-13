# SMART GESTION — Development Log

## Phase 1 — Architecture, Database Schema & Working Multilingual Skeleton
**Date:** 2026-12-09  
**Status:** Completed & Tested

### Completed Deliverables
1. **Architecture & Engineering Specifications (`docs/`):**
   - `docs/ARCHITECTURE.md`: Modular multi-tenant system design, folder structure, REST API v1 contract, 7 technical risks & mitigations, and LAN vs Edge-Offline operational boundaries.
   - `docs/DATABASE_ERD.md`: Normalized 34-table relational database design using exact `NUMERIC(18, 2)` / `NUMERIC(18, 4)` decimal types (zero floating-point columns).
   - `docs/HARDWARE_AND_LAN.md`: Windows Central Server <-> Android Wi-Fi PWA protocol (local TLS CA for Secure Context Service Worker & Camera), USB/Bluetooth HID + Android Camera barcode scanning (`EAN-13` internal `200` prefix & `Code 128`), and dual-path A4/80mm/58mm/label printing.
   - `docs/ROADMAP.md`: Phased execution plan across Phases 1–10.
2. **Backend (`backend/`):**
   - FastAPI + SQLAlchemy 2.0 + Pydantic v2 + bcrypt + PyJWT.
   - Initial Alembic migration `0001_initial_schema` generated and applied cleanly to PostgreSQL 16 (`34` domain tables + `alembic_version`).
   - Idempotent seed script (`python -m app.db.seed`) populating `DZD` (`دج`), 8 default RBAC roles, 6 business activities, 2 branches (Algiers Central & Oran Distribution), baseline catalog/stock/sales/purchases/expenses, and test accounts.
   - Live REST v1 endpoints: `GET /api/v1/health`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, `PATCH /api/v1/auth/preferences`, `GET /api/v1/dashboard/summary`, `GET /api/v1/settings/organization`, `PUT /api/v1/settings/organization`.
   - Automated `pytest` suite: `5 passed` (verifying all 34 tables, zero float columns, health probe, bcrypt hash storage, live language switching without logout, audit logging, branch-filtered dashboard KPIs, and RBAC `403` protection).
3. **Frontend PWA (`frontend/`):**
   - React 19 + TypeScript + Vite + Tailwind CSS v4 + IndexedDB (`idb`) + PWA `manifest.webmanifest` & `sw.js`.
   - Separate localization files (`ar.json`, `fr.json`, `en.json`) with Arabic RTL default and live switching to French/English LTR without logout.
   - Login page with live server/PostgreSQL status bar, 15-KPI Executive Dashboard with 7-day SVG chart, low-stock alerts, filters, and searchable/sortable/paginated transactions table, Modular Settings page with logo upload, brand color picker, and live module activation toggles (e.g., Travel Agency & Tourism).
   - Automated `vitest` suite (`2 passed`) + production bundle build (`tsc -b && vite build` succeeded).

### Remaining Roadmap Tasks (Phases 2–10)
- Phase 2: Full User CRUD, RBAC permission matrix UI, Organization & Branch CRUD, Audit Log viewer.
- Phase 3: Unified Products/Services/Packages CRUD, Categories/Units, EAN-13 & Code 128 Barcode generation, scanning & label printing.
- Phase 4: High-speed POS checkout, row-locked concurrent stock deduction, receipts, split/credit payments, Cash Register session open/close/reconciliation.
- Phase 5: Purchases, Supplier management, Multi-warehouse transfers, physical inventory counts & immutable stock ledger UI.
- Phase 6: Accounting, Customer/Supplier account statements & debts, Expenses, PDF/Excel reports.
- Phase 7: Optional Travel Agency & Tourism module + customizable document templates.
- Phase 8: Full offline IndexedDB transaction queue & `/api/v1/sync/batch` conflict reconciliation.
- Phase 9: Multi-user concurrency, security, offline & thermal print QA.
- Phase 10: Windows installer/startup packaging, local HTTPS CA generator, encrypted automated/USB backup & restore.


---

## Phase 2 — Authentication Hardening, RBAC Employees/Roles/Permissions, Multi-Organization/Branch Management & Audit Logs
**Date:** 2026-12-09  
**Status:** Completed & Tested

### Completed Deliverables
1. **Authentication & RBAC Engine (`backend/app/api/deps.py`, `backend/app/api/v1/auth.py`):**
   - Added `AuthContext` resolving active tenant `organization_id`, effective `permission_codes` across 22 granular permissions, and `allowed_branch_ids` branch-level restrictions.
   - Added `POST /api/v1/auth/change-password` (verifying current password, hashing new password with bcrypt, recording `auth.password_changed` in `audit_logs`).
   - Added `POST /api/v1/auth/switch-organization` allowing Super Administrators to switch isolated tenant contexts seamlessly.
   - Enforced branch-level query isolation on `GET /api/v1/dashboard/summary` (branch-restricted staff only see authorized branches and receive `403` if querying unauthorized branches).
2. **Employees, Roles, Permissions & Security Audit Trail (`backend/app/api/v1/users.py`, `UsersAndRolesPage.tsx`):**
   - Seeded default permission matrix across all 8 default roles (`super_admin`, `admin`, `manager`, `accountant`, `cashier`, `sales_employee`, `inventory_manager`, `read_only`).
   - Full Employee CRUD (`GET/POST /api/v1/users`, `PUT/POST /api/v1/users/{id}`) with role + branch assignment, password reset, activation/deactivation (with self-deactivation protection), and `AuditLog` tracking.
   - Custom role creation & live Role Permission Matrix editor (`GET/POST /api/v1/roles`, `PUT/POST /api/v1/roles/{id}/permissions`).
   - Chronological Login History & Sensitive Audit Log viewer (`GET /api/v1/audit-logs`).
3. **Organizations, Branches & Business Activities (`backend/app/api/v1/organizations.py`, `OrganizationsBranchesPage.tsx`):**
   - Multi-Branch CRUD (`GET/POST /api/v1/branches`, `PUT/POST /api/v1/branches/{id}`) with automatic default Warehouse & Cash Register provisioning.
   - Custom Business Activities management in Arabic, French, and English (`GET/POST /api/v1/business-activities`).
   - Multi-Organization creation & live tenant switcher (`GET/POST /api/v1/organizations`) with strict cross-organization data isolation.
4. **Automated Test Suites:**
   - Backend `pytest`: `8 passed` (`test_phase1_api.py` + `test_phase2_rbac_and_orgs.py`).
   - Frontend `vitest` (`3 passed`) + production build (`tsc -b && vite build` succeeded).

---

## Phase 3 — Unified Products & Services Catalog, Hierarchical Categories, Units, Custom Fields & Complete Barcode Management
**Date:** 2026-12-09  
**Status:** Completed & Tested

### Completed Deliverables
1. **Unified Items, Categories, Units & Activity Custom Fields (`backend/app/api/v1/catalog.py`, `backend/app/schemas/catalog.py`, `ItemsPage.tsx`):**
   - Full CRUD, search (trilingual name, SKU, or any assigned primary/secondary barcode), multi-facet filtering, sorting, pagination, and offline IndexedDB snapshot fallback for physical products, services, non-stock items, packages, and custom items.
   - Strict non-stock service rule: `service` and `non_stock` items automatically enforce `track_inventory = False` and `min_stock_level = 0` so services never generate inventory movements.
   - Sensitive price modification auditing: dedicated `items.price_changed` audit event recording `before_json` and `after_json` Decimal prices whenever purchase, selling, or wholesale prices change.
   - Hierarchical Categories (`parent_id` with cycle prevention), Units of Measurement (`allow_decimals`), Suppliers lookup, offline local image upload, and Business-Activity-scoped dynamic Custom Fields (`entity_type = 'item'`).
2. **Barcode Engine, Multi-Barcode Registry, Scanning & Vector PDF / Thermal Label Studio (`backend/app/services/barcode_engine.py`, `backend/app/api/v1/barcodes.py`, `frontend/src/lib/barcode.ts`, `useBarcodeScanner.ts`, `BarcodesPage.tsx`):**
   - ISO/IEC 15420 **EAN-13** (95-module binary encoder + GS1 modulo-10 check-digit computation/validation) and ISO/IEC 15417 **Code 128-B** (107-symbol width table + checksum + 13-module stop pattern) implemented on both backend and offline-ready frontend.
   - GS1 transparency enforcement: internally generated EAN-13 codes strictly use Restricted Circulation prefix `200` (`INT-200`, `is_internal_generated = True`), and Code 128 internal codes use `SG-`, never misrepresenting internal codes as commercial GS1 global prefixes.
   - Multi-barcode assignment per product, organization-wide duplicate prevention (`409 Conflict`), primary barcode promotion/fallback deletion, bulk barcode generation for unbarcoded items, and instant lookup (`GET /api/v1/barcodes/lookup/{code}`).
   - USB & Bluetooth HID keyboard-wedge rapid-burst scanner hook (`useBarcodeScanner`), Android/Web camera `BarcodeDetector` live stream scanner, and manual entry fallback.
   - Configurable label presets (`50x30`, `40x25`, `38x25` thermal rolls & `A4_3x8` 24-up sheets) with independent print language (`ar` RTL shaped via `arabic-reshaper` + `python-bidi` + Unicode TTF, `fr`, `en`), direct `@page` millimeter printing, and server-side ReportLab vector `application/pdf` export (`POST /api/v1/barcodes/labels/pdf`).
3. **Issues Discovered & Fixed During Phase 3:**
   - Fixed modulo-10 check digits on the 3 Phase 1 seeded internal `200`-prefix barcodes (`2000000000107`, `2000000000206`, `2000000000305`) in both `seed.py` and the live PostgreSQL database after strict EAN-13 check-digit validation flagged the legacy `8/7/6` digits.
   - Enabled `cors: true` in `vite.config.ts` and restarted the pre-hibernation Vite proxy daemon after a post-resume `403` blocked `POST /api/v1/auth/login` before reaching FastAPI.
   - Refined the 1280px Arabic RTL catalog table and filter bar layout to achieve zero horizontal overflow (`911px / 911px`) with BiDi-isolated price/tax spans and separate Company / SKU lines in the Label Preview Studio.
4. **Automated Test Suites:**
   - Backend `pytest`: `12 passed` (`test_phase1_api.py`, `test_phase2_rbac_and_orgs.py`, `test_phase3_catalog_barcodes.py`).
   - Frontend `vitest`: `6 passed` (`app.test.tsx`, `phase3_barcode.test.ts`), `oxlint`: `0 errors`, production build (`tsc -b && vite build`): succeeded.


## Phase 4 — Complete Point of Sale (POS) & Cash Register
**Date:** 2026-12-09  
**Status:** Completed & Tested

### Completed Deliverables
1. **Point of Sale (POS) Engine, Split/Credit Payments, Returns & Authorized Cancellations (`backend/app/api/v1/pos.py`, `backend/app/schemas/pos.py`, `frontend/src/pages/PosPage.tsx`, `frontend/src/lib/pos.ts`, `frontend/src/lib/posApi.ts`):**
   - Fast touch/keyboard POS screen with instant product search (trilingual name, SKU, barcode), global USB/Bluetooth HID keyboard-wedge scanner integration (`useBarcodeScanner`), visual product cards, quantity controls, per-line price/discount adjustments, order-level discount, and exact `Decimal` / integer-cents DZD tax (TVA) and grand-total calculations.
   - Multi-method payments (`cash`, `card`, `ccp`, `bank_transfer`, `check`), multi-leg split payments (e.g., Cash + CCP), walk-in and registered customer selection with real-time customer balance display, and partial/credit sales enforcing customer registration and `credit_limit` checks.
   - Strict stock & concurrency guarantees on PostgreSQL 16: `SELECT ... FOR UPDATE` row-level locks on `Inventory` (only for physical `track_inventory=True` items; `service` and `non_stock` items never deduct stock or create `StockMovement` rows), serialized `INV-YYYY-NNNNN` invoice allocation via `SELECT ... FOR UPDATE` on `Organization`, and `(organization_id, idempotency_key)` deduplication.
   - Sales history with full returns (`POST /api/v1/pos/sales/{id}/return` — restores physical inventory, posts refund payment/cash drawer outflow, adjusts customer debt, logs `pos.sale_returned`) and permission-gated cancellations (`POST /api/v1/pos/sales/{id}/cancel` — requires `pos.cancel_sale`, hidden/403 for cashiers, allowed for administrators, logs `pos.sale_cancelled`).
   - Offline-first resilience: IndexedDB bootstrap/catalog snapshots plus automatic offline sale queueing (`sync_queue` keyed by `idempotency_key`) when the LAN server is unreachable, with automatic `online`-event and one-click manual sync replay.
2. **Thermal Receipt (58mm / 80mm) & A4 Invoice PDF / Direct Print Engine (`backend/app/services/invoice_pdf.py`, `GET /api/v1/pos/sales/{id}/pdf`):**
   - Offline ReportLab PDF generator supporting `a4`, `80mm`, and `58mm` paper formats in `ar` (RTL shaped via `arabic-reshaper` + `python-bidi` + Unicode TTF), `fr`, and `en`, with direct hidden-iframe browser printing and one-click PDF export.
3. **Cash Register Sessions, Deposits/Withdrawals, Reconciliation & Daily Sales Report (`backend/app/api/v1/cash_register.py`, `frontend/src/pages/CashRegisterPage.tsx`):**
   - Branch-scoped cash register listing, session opening (`POST /api/v1/cash-sessions/open`), cash deposits (`inflow`) and withdrawals (`outflow`) (`POST /api/v1/cash-sessions/{id}/transactions`), session ledger, closing reconciliation (`POST /api/v1/cash-sessions/{id}/close`) comparing expected vs. counted cash with exact DZD difference calculation, and daily sales breakdown report (`GET /api/v1/pos/reports/daily`) by payment method.
4. **Issues Discovered & Fixed During Phase 4:**
   - Added PostgreSQL `SELECT ... FOR UPDATE` serialization on the tenant `Organization` row inside `_next_invoice_number` so simultaneous checkouts across multiple registers allocate gap-free sequential `INV-YYYY-NNNNN` numbers without `UniqueViolation` races.
   - Overrode unlayered `.sg-input` width/padding rules (`!ps-10`, `!w-16`, `!w-20`, `!w-24`, `!w-28`, `!w-32`, `!w-44`) and refined product card breakpoints (`sm:grid-cols-2 2xl:grid-cols-3`) so RTL search icons, DZD prices, stock badges, and inline numeric inputs render cleanly at 1280px with zero horizontal overflow in Arabic, French, and English.
   - Replaced floating-point difference preview in `CashRegisterPage.tsx` with exact integer-cents subtraction (`fromCents(toCents(counted) - toCents(expected))`).
5. **Automated, Concurrency & Live Browser Verification:**
   - Backend `pytest`: `18 passed` (`test_phase1_api.py`, `test_phase2_rbac_and_orgs.py`, `test_phase3_catalog_barcodes.py`, `test_phase4_pos_and_cash.py`).
   - Live PostgreSQL 16 concurrency test: 2-way simultaneous oversell attempt (`3 + 3 > 5` units of `POS-PRN-80`) returned `[201, 409]` with exact stock `2.0000` (restored to `5.0000` on cleanup), and 4-way simultaneous checkouts allocated 4 distinct sequential invoice numbers (`INV-2026-00008`..`00011`) with zero errors.
   - Frontend `vitest`: `10 passed` (including cart `Decimal`/cents math and offline sale queue/replay tests), `oxlint`: `0 errors`, production build (`tsc -b && vite build`): succeeded, `277` top/nested locale keys parity-verified across `ar.json`, `fr.json`, and `en.json`.
   - End-to-end browser verification passed across all 9 workflows (`cashier` & `admin` roles, deposits/withdrawals, barcode scan, split Cash+CCP sale, 80mm/58mm/A4 PDF export, service partial-credit sale, return, cashier cancel restriction vs. admin cancel, register reconciliation close with `-50,00 دج` difference, daily report, and AR/FR/EN zero-overflow check).


## Phase 5 — Purchases, Multi-Warehouse Inventory & Supplier Management
**Date:** 2026-12-09  
**Status:** Completed & Tested

### Completed Deliverables
1. **Supplier Management, Payable Settlements & Chronological Account Statements (`backend/app/api/v1/suppliers.py`, `frontend/src/pages/SuppliersPage.tsx`):**
   - Full supplier CRUD (`POST /api/v1/suppliers`, `POST /api/v1/suppliers/{id}/update`) with sequential `SUP-NNN` codes, NIF tax IDs, opening payable balances, active/archived toggles, and summary debt KPIs.
   - General and invoice-linked outbound supplier payments (`POST /api/v1/suppliers/{id}/payments`) across `cash`, `bank_transfer`, `ccp`, `card`, and `check`, integrating directly with open `CashSession` drawer outflows when paid in cash.
   - Chronological Supplier Account Statement (`GET /api/v1/suppliers/{id}/statement` & `/pdf`) combining opening balance, received/returned purchases, and payments with running payable balance and offline A4 ReportLab PDF export in `ar` (RTL), `fr`, and `en`.
2. **Multi-Warehouse Inventory, Operations, Transfers, Physical Counts & Stock Movement Ledger (`backend/app/api/v1/inventory.py`, `frontend/src/pages/InventoryPage.tsx`):**
   - Branch-scoped warehouse creation and updates (`GET/POST /api/v1/warehouses`, `POST /api/v1/warehouses/{id}/update`), per-warehouse SKU count, unit totals, and exact `Decimal` cost & retail DZD valuation (`GET /api/v1/inventory`, `GET /api/v1/inventory/report/pdf`).
   - Row-locked (`SELECT ... FOR UPDATE`) stock operations (`POST /api/v1/inventory/operations`): `entry` (with weighted moving average cost & optional `expiry_date`), `exit`, direct target `adjustment`, `damaged` write-off, and `expired` write-off, strictly rejecting `service`/`non_stock` items (`400 Bad Request`) and insufficient stock (`409 Conflict`).
   - Deadlock-free atomic inter-warehouse stock transfers (`POST /api/v1/inventory/transfers`) locking source and destination rows in deterministic warehouse-ID order and recording paired `transfer_out` + `transfer_in` ledger entries.
   - Physical inventory counting (`POST /api/v1/inventory/physical-count`) loading live warehouse balances, previewing variances, committing `adjustment` movements for non-zero variances, and recording before/after quantities in `AuditLog`.
   - Paginated, filterable immutable `stock_movements` ledger UI (`GET /api/v1/inventory/movements`).
3. **Purchase Orders, Supplier Invoices/Receipts, Partial Payments & Purchase Returns (`backend/app/api/v1/purchases.py`, `frontend/src/pages/PurchasesPage.tsx`, `frontend/src/lib/supplyChainMath.ts`, `backend/app/services/supply_chain_pdf.py`):**
   - Unified purchase builder supporting both **Purchase Orders** (`mode='order'`, `PO-YYYY-NNNNN`, zero stock/debt mutation until received) and **Immediate Supplier Receipts/Invoices** (`mode='receipt'`, `PUR-YYYY-NNNNN`, automatic warehouse stock increment, weighted average cost & `Item.purchase_price` update, `Supplier.current_balance` payable debt update, and optional full/partial initial payment).
   - One-click **Receive PO** (`POST /api/v1/purchases/{id}/receive`), **Add Purchase Payment** (`POST /api/v1/purchases/{id}/payments`), **Purchase Return** (`POST /api/v1/purchases/{id}/return` reversing warehouse stock, reducing unpaid supplier debt, and recording inbound supplier refund), and **A4 Purchase PDF Export** (`GET /api/v1/purchases/{id}/pdf`).
4. **Issues Discovered & Fixed During Phase 5:**
   - Constrained the 2-column purchase builder grid with `xl:grid-cols-[minmax(0,1fr)_320px]` and `min-w-0` / `max-w-full` on `<select>` wrappers after French browser testing caught long French `<option>` text expanding the `1fr` track past 1280px (`1298px -> 1220px <= 1280px` verified after fix).
   - Added `paid`, `ordered`, `draft`, `returned`, and `cancelled` keys to `dashboard.transactions.statuses` across `ar.json`, `fr.json`, and `en.json` (`754` leaf keys parity-verified) after noticing `INV-2026-00006` (`returned`) rendered a raw key on the Executive Dashboard.
5. **Automated & Live Browser Verification:**
   - Backend `pytest`: `21 passed` (`test_phase1_api.py` through `test_phase5_supply_chain.py`).
   - Frontend `vitest`: `11 passed` (including `phase5_supply_chain.test.ts`), `oxlint`: `0 errors`, production build (`tsc -b && vite build`): succeeded.
   - End-to-end browser verification on live PostgreSQL 16 verified supplier `SUP-003` creation/payment/statement PDF, `PO-2026-00001` creation -> receipt -> partial payment -> PDF, warehouse `WH-ALG-DEPOT2` creation -> stock transfer -> damaged write-off -> physical count reconciliation -> movement ledger & valuation PDF, and zero horizontal overflow + zero raw keys across Arabic RTL, French LTR, and English LTR.

## Phase 6 — Accounting, Customer/Supplier Debts & Unified Reports (PDF & Excel)
**Date:** 2026-12-10  
**Status:** Completed & Tested

### Completed Deliverables
1. **Customer Management, Credit Limits, Local Attachments, Settlements & Account Statements (`backend/app/api/v1/customers.py`, `frontend/src/pages/CustomersPage.tsx`, `frontend/src/lib/financeMath.ts`):**
   - Full customer CRUD (`GET/POST /api/v1/customers`, `POST /api/v1/customers/{id}/update`) with sequential `CUS-NNN` code allocation, NIN/NIF IDs, categories (`regular`, `retail`, `wholesale`, `vip`, `corporate`), opening receivable balances, credit limits, and centime-exact credit utilization alerts (`withinLimit`, `nearLimit` >= 80%, `overLimit` > 100%).
   - General and credit-sale-linked inbound customer payments (`POST /api/v1/customers/{id}/payments`) across `cash`, `ccp`, `bank_transfer`, `card`, and `check`, integrating with open `CashSession` inflows and generating offline A4 Payment Receipt PDFs (`GET /api/v1/payments/{id}/receipt/pdf`).
   - Offline local customer attachment storage (`POST /api/v1/customers/{id}/attachments`, `GET /api/v1/customers/{id}/attachments/{att_id}/download`, stored under `backend/uploads/customer_attachments` and indexed in `documents`) plus chronological Customer Account Statements (`GET /api/v1/customers/{id}/statement`) with both **A4 PDF** (`/statement/pdf`) and **Excel `.xlsx`** (`/statement/xlsx`, RTL sheet for Arabic) exports.
2. **Accounting, Bank/CCP/Treasury Structure, Expense Vouchers, Other Income, Internal Transfers, Debts & P&L Summaries (`backend/app/api/v1/accounting.py`, `frontend/src/pages/AccountingPage.tsx`):**
   - Configurable trilingual financial categories (`income` / `expense`) and Bank, CCP & Treasury Safe accounts (`SAFE-MAIN`, `BANK-BNA`, `CCP-POSTE`, plus custom accounts) via `GET/POST /api/v1/accounting/structure` with live DZD balances computed from payments, tagged expenses/incomes, and internal transfers (zero schema migration required — reuses `settings`, `payments`, `expenses`, and `documents`).
   - Immutable operating Expense Vouchers (`GET/POST /api/v1/accounting/expenses`, `GET /api/v1/accounting/expenses/{id}/pdf`), Miscellaneous Operating Income (`GET/POST /api/v1/accounting/incomes`), Internal Cash/Bank/CCP Transfers (`GET/POST /api/v1/accounting/transfers`), Consolidated Customer Receivables & Supplier Payables (`GET /api/v1/accounting/debts`), and Profit & Loss (P&L) + Daily (14d) + Monthly (12m) + Branch Financial Summaries (`GET /api/v1/accounting/summary`).
3. **Unified 12-Report Analytics Hub with Landscape A4 PDF & Excel (`.xlsx`) Export (`backend/app/api/v1/reports.py`, `backend/app/services/finance_exports.py`, `frontend/src/pages/ReportsPage.tsx`):**
   - Unified analytics engine (`GET /api/v1/reports/analytics`, `/reports/export/pdf`, `/reports/export/xlsx`) covering all 12 report types (`sales`, `purchases`, `profit`, `expenses`, `inventory`, `customers`, `suppliers`, `cashier`, `user_activity`, `branches`, `products`, `activities`) with date-range & branch filters, localized ReportLab PDF shaping, and `openpyxl` Excel workbooks (`sheet_view.rightToLeft = True` for Arabic).
4. **Issues Discovered & Fixed During Phase 6:**
   - Fixed `BusinessActivity` query in `reports.py` (`report_type="activities"`) to filter by `BusinessActivity.is_active.is_(True)` rather than `organization_id` (as `BusinessActivity` is the shared vertical catalog).
   - Added `customersPage.cat_retail` across `ar.json`, `fr.json`, and `en.json` (`943` parity-verified leaf keys) and case-insensitive/legacy alias normalization (`logistics` -> `TRANSPORT`, `utilities` -> `UTILITIES`) in `AccountingPage.tsx` so Phase 1 seeded records render localized labels with zero raw DB codes.
5. **Automated & Live Browser Verification:**
   - Backend `pytest`: `24 passed` (`test_phase1_api.py` through `test_phase6_finance.py`, verifying all 12 reports + PDF + `.xlsx` exports, RBAC, credit settlements, attachments, transfers, and P&L equations).
   - Frontend `vitest`: `14 passed` (`5` test files including `phase6_finance.test.ts`), `oxlint`: `0 errors`, production build (`tsc -b && vite build`): succeeded.
   - End-to-end browser verification on live PostgreSQL 16 confirmed customer `CUS-004` creation, cash debt collection & receipt PDF, statement PDF/Excel export, local PDF attachment upload, expense voucher & PDF, other income, `BANK-BNA -> SAFE-MAIN` transfer balance shift, P&L & debts views, reports PDF/Excel exports, cashier RBAC isolation, and zero horizontal overflow at 1280px across Arabic RTL, French LTR, and English LTR.

## Multi-Network Connectivity System (2026-12-12)
- Added `backend/app/services/lan_discovery.py` and `backend/app/api/v1/network.py` (`/api/v1/network/info`, `/api/v1/network/bluetooth/export`, `/api/v1/network/bluetooth/import`).
- Added dynamic server origin support in `frontend/src/lib/api.ts`, `frontend/src/lib/networkManager.ts`, `frontend/src/pages/NetworkSettingsPanel.tsx` (embedded in `SettingsPage.tsx`), and `networkPage` translations (`ar/fr/en`).
- Verified with `backend/tests/test_network_connectivity.py` (1 passed) and `frontend/src/__tests__/network_connectivity.test.ts` (vitest 18/18 passed).
- Added device registration/revocation endpoints (`/api/v1/network/devices*`), `vpn` mode in `networkManager.ts`, and `deploy/windows/install-server-service.ps1` for Windows auto-start & recovery.
- Fixed all 5 `API_BASE` -> `getApiBase()` usages (`api.ts`, `posApi.ts`, `financeApi.ts`, `operationsApi.ts`, `supplyChainApi.ts`).
- Built standalone Electron desktop clients (`SMART-GESTION-Modern-x64.exe` v35.2.0; `SMART-GESTION-Legacy-x64.exe` & `SMART-GESTION-Legacy-x86.exe` v22.3.27 with `downlevel-legacy-css.mjs`).
- Added `.github/workflows/build-windows-release.yml` for native Windows Central Server (PyInstaller) + Electron CI & GitHub Release.
- Added Ed25519 offline licensing (`licensing.py`, `license.py`), `tools/license-admin/` owner panel, `LicenseActivationPanel.tsx`, and `test_licensing_and_devices.py` (2 passed).
- Built Cloud Owner Administration Platform (`cloud-admin/backend`, `cloud-admin/frontend/index.html`, `cloud-admin/deploy/docker-compose.yml`, `docs/CLOUD_OWNER_DEPLOYMENT.md`); verified with `test_cloud_owner_platform.py` (1 passed).
