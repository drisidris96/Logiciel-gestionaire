# SMART GESTION — 10-Phase Engineering Roadmap

Each phase is strictly scoped, tested via automated suites, and verified manually before advancing to the next phase.

---

## Phase Overview & Milestones

| Phase | Focus Area | Key Deliverables | Status |
| :---: | :--- | :--- | :---: |
| **Phase 1** | **Architecture, Schema & Working Skeleton** | Architecture/ERD/LAN/Hardware docs, complete 34-table Alembic initial migration on PostgreSQL 16, FastAPI `/health`, `/auth`, `/dashboard`, `/settings`, React + TS + Tailwind v4 PWA skeleton with live `ar`/`fr`/`en` RTL/LTR switching, Login, 15-KPI Dashboard, Modular Settings, automated tests. | **Completed** |
| **Phase 2** | **Auth, RBAC, Multi-Org/Branch & Shell Hardening** | Full user CRUD, 8 default roles + 22-permission matrix & custom roles, branch-scoped data guards, login history & sensitive audit trail UI, multi-organization & multi-branch CRUD with auto-warehouse/register provisioning. | **Completed** |
| **Phase 3** | **Items, Services, Categories, Units & Barcodes** | Unified physical/service/package catalog, custom activity fields, EAN-13 (`200` internal prefix) & Code 128 generator, USB/Bluetooth HID + Android camera scanner, configurable label preview & PDF/thermal print. | **Completed** |
| **Phase 4** | **Complete Point of Sale (POS) & Cash Register** | High-speed touch/keyboard POS, barcode scan-to-cart, mixed products & services, split/credit payments, row-locked concurrent stock deduction, returns/authorized cancellations, cashier sessions & reconciliation, 80mm/58mm/A4 receipts. | **Completed** |
| **Phase 5** | **Purchases, Multi-Warehouse Inventory & Suppliers** | Supplier profiles/balances, Purchase Orders -> Receipts -> Supplier Invoices, multi-warehouse stock transfers, physical inventory counts, damaged/expired tracking, immutable `stock_movements` ledger UI. | **Completed** |
| **Phase 6** | **Accounting, Customer/Supplier Debts & Reports** | Customer CRUD + credit limits + account statements, supplier debt settlements, income/expense vouchers, bank/cash transfers, P&L and branch financial reports with PDF & Excel export. | **Completed** |
| **Phase 7** | **Travel Agency Module & Custom Document Templates** | Optional Tourism module (Customer travel files, passports/visas with restricted access, flights, hotels, Umrah & Hajj packages), customizable business activities & multilingual document templates. | Pending |
| **Phase 8** | **Offline Edge Queue, LAN Sync & Android PWA** | Full IndexedDB catalog mirror + offline transaction queue, idempotent `/api/v1/sync/batch` reconciliation & conflict inspector, local HTTPS CA scripts & installable Android PWA verification. | Pending |
| **Phase 9** | **Security, Concurrency, Offline & Print QA** | Multi-user race-condition stress tests, RBAC/tenant isolation penetration tests, offline disconnect/reconnect chaos tests, Arabic/French/English thermal & A4 print verification. | Pending |
| **Phase 10** | **Windows Packaging, Backups & Operations Kit** | Automated/manual encrypted `pg_dump` backup & verified USB/HDD restore module, Windows installer/startup scripts, firewall & local TLS setup, operator & disaster-recovery manuals. | Pending |
