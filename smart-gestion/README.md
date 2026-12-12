# SMART GESTION — Multi-Activity Offline Business Management System

**SMART GESTION** is a modular, multi-user, offline-first Enterprise Resource Planning (ERP) and Point-of-Sale (POS) platform built for **Windows Central Local Servers** and **Android PWA smartphones/tablets** operating over local Wi-Fi / Ethernet LAN without requiring cloud hosting or internet access.

- **Default Currency:** Algerian Dinar (`DZD` / `دج`) — exact fixed-point `NUMERIC(18, 2)` precision
- **Default Timezone:** `Africa/Algiers`
- **Supported Languages:** Arabic (`ar`, Default, `RTL`), French (`fr`, `LTR`), English (`en`, `LTR`) — switchable live without logging out
- **Stack:** PostgreSQL 16 + Alembic + Python FastAPI + React 19 + TypeScript + Tailwind CSS v4 + IndexedDB PWA

---

## Architecture & Engineering Documentation

- [System & API Architecture, Risks, and Offline Limitations](docs/ARCHITECTURE.md)
- [Database Entity-Relationship Design (34 Normalized Tables)](docs/DATABASE_ERD.md)
- [Windows / Android LAN Communication, Barcode Scanners & Printers](docs/HARDWARE_AND_LAN.md)
- [10-Phase Engineering Roadmap](docs/ROADMAP.md)
- [Development & Verification Log](DEVELOPMENT_LOG.md)

---

## Project Structure

```text
smart-gestion/
├── docker-compose.yml                 # PostgreSQL 16 local database service
├── .env.example                       # Environment template
├── docs/                              # Architecture, ERD, LAN/Hardware & Roadmap docs
├── deploy/windows/                    # Windows server startup & Private LAN firewall scripts
├── backend/                           # Python 3.12 + FastAPI + SQLAlchemy 2.0 + Alembic
│   ├── alembic/versions/              # 0001_initial_schema (34 normalized tables)
│   ├── app/                           # Core config, models, schemas, REST v1 routers, DB seed
│   └── tests/                         # Automated pytest suite
└── frontend/                          # React + TypeScript + Tailwind CSS v4 + IndexedDB PWA
    ├── public/                        # PWA manifest.webmanifest, Service Worker, local icons
    └── src/                           # i18n (ar/fr/en), components, pages, offlineDb, Vitest tests
```

---

## Exact Setup & Run Commands

### 1. Start Central PostgreSQL 16 Database
```bash
cd smart-gestion
cp .env.example .env
docker compose up -d postgres
```

### 2. Install Backend Dependencies, Run Migrations & Seed Baseline Data

**Linux / macOS:**
```bash
cd smart-gestion/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Apply all 34 normalized relational tables to PostgreSQL 16
alembic upgrade head

# Seed DZD currency, 8 RBAC roles, business activities, branches, and demo accounts
python -m app.db.seed

# Start FastAPI server bound to LAN interfaces
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

**Windows (PowerShell / CMD):**
```powershell
cd smart-gestion\backend
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
alembic upgrade head
python -m app.db.seed
uvicorn app.main:app --host 0.0.0.0 --port 8000
```
*(Or double-click `deploy\windows\start-server.bat` and run `deploy\windows\configure-lan-firewall.ps1` once as Administrator to allow Android devices on Private Wi-Fi).*

### 3. Install & Start React + TypeScript PWA Frontend
```bash
cd smart-gestion/frontend
npm install
npm run dev -- --host 0.0.0.0 --port 5173
```

### 4. Run Automated Tests
```bash
# Backend API, RBAC, Decimal precision & 34-table schema tests
cd smart-gestion/backend
.venv/bin/pytest -v

# Frontend RTL/LTR localization & DZD decimal formatter tests
cd smart-gestion/frontend
npm test
npm run build
```

---

## Phase 1 Verification Credentials

| Role | Username / Email | Password | Capabilities |
| :--- | :--- | :--- | :--- |
| **Super Administrator** | `admin` (`admin@smartgestion.local`) | `SmartGestion@2026` | Full dashboard, branch filters, company identity, brand colors & modular activation |
| **Cashier** | `cashier` (`cashier@smartgestion.local`) | `Cashier@2026` | Dashboard viewing, language/theme switching, read-only settings (RBAC enforced) |
