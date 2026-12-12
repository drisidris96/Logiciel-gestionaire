# SMART GESTION — Database Entity Relationship Design (ERD)

**Database Engine:** PostgreSQL 16 (Primary Central Server) | SQLite 3 (Isolated Unit Testing)  
**Migration Tool:** Alembic + SQLAlchemy 2.0 Declarative ORM  
**Primary Key Strategy:** UUID (36-char canonical UUID) for offline-safe distributed record creation without ID collisions  
**Monetary Precision:** `NUMERIC(18, 2)` for currency amounts (`DZD`); `NUMERIC(18, 4)` for unit prices, tax rates, and fractional quantities. **Zero floating-point columns.**

---

## 1. Core Relational Domains

The SMART GESTION relational schema is normalized (3NF) and organized into **8 cohesive domains** comprising **34 tables**:

1. **Tenant, Branch & Customization (`6 tables`):** `organizations`, `branches`, `business_activities`, `organization_modules`, `settings`, `custom_fields`
2. **Identity, RBAC & Security Audit (`6 tables`):** `users`, `roles`, `permissions`, `role_permissions`, `user_roles`, `audit_logs`
3. **Catalog & Barcode Engine (`5 tables`):** `currencies`, `units`, `item_categories`, `items`, `item_barcodes`
4. **Commercial Partners (`2 tables`):** `customers`, `suppliers`
5. **Warehousing & Immutable Stock Ledger (`3 tables`):** `warehouses`, `inventory`, `stock_movements`
6. **Sales, Purchases & Financial Transactions (`6 tables`):** `sales`, `sale_items`, `purchases`, `purchase_items`, `payments`, `expenses`
7. **Cash Register Sessions (`3 tables`):** `cash_registers`, `cash_sessions`, `cash_transactions`
8. **Documents, Tourism, Offline Sync & Backups (`3+ tables`):** `documents`, `travel_files`, `sync_operations`

---

## 2. Entity-Relationship Diagram (Mermaid)

```mermaid
erDiagram
    ORGANIZATIONS ||--o{ BRANCHES : "has"
    ORGANIZATIONS ||--o{ ORGANIZATION_MODULES : "configures"
    ORGANIZATIONS ||--o{ USERS : "employs"
    ORGANIZATIONS ||--o{ CUSTOMERS : "serves"
    ORGANIZATIONS ||--o{ SUPPLIERS : "buys_from"
    ORGANIZATIONS ||--o{ ITEMS : "catalogs"
    ORGANIZATIONS ||--o{ SETTINGS : "stores"
    ORGANIZATIONS ||--o{ CUSTOM_FIELDS : "extends"

    BUSINESS_ACTIVITIES ||--o{ BRANCHES : "classifies"
    BUSINESS_ACTIVITIES ||--o{ ITEMS : "scopes"

    USERS ||--o{ USER_ROLES : "assigned"
    ROLES ||--o{ USER_ROLES : "grants"
    ROLES ||--o{ ROLE_PERMISSIONS : "contains"
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : "defines"
    USERS ||--o{ AUDIT_LOGS : "triggers"

    ITEM_CATEGORIES ||--o{ ITEMS : "categorizes"
    UNITS ||--o{ ITEMS : "measures"
    ITEMS ||--o{ ITEM_BARCODES : "identifies"

    BRANCHES ||--o{ WAREHOUSES : "operates"
    WAREHOUSES ||--o{ INVENTORY : "holds"
    ITEMS ||--o{ INVENTORY : "tracked_in"
    WAREHOUSES ||--o{ STOCK_MOVEMENTS : "logs"
    ITEMS ||--o{ STOCK_MOVEMENTS : "moves"

    BRANCHES ||--o{ CASH_REGISTERS : "hosts"
    CASH_REGISTERS ||--o{ CASH_SESSIONS : "opens"
    USERS ||--o{ CASH_SESSIONS : "operates"
    CASH_SESSIONS ||--o{ CASH_TRANSACTIONS : "records"

    CUSTOMERS ||--o{ SALES : "places"
    BRANCHES ||--o{ SALES : "executes"
    SALES ||--o{ SALE_ITEMS : "contains"
    ITEMS ||--o{ SALE_ITEMS : "sold_as"

    SUPPLIERS ||--o{ PURCHASES : "fulfills"
    BRANCHES ||--o{ PURCHASES : "receives"
    PURCHASES ||--o{ PURCHASE_ITEMS : "contains"
    ITEMS ||--o{ PURCHASE_ITEMS : "purchased_as"

    CUSTOMERS ||--o{ PAYMENTS : "remits"
    SUPPLIERS ||--o{ PAYMENTS : "paid_via"
    CUSTOMERS ||--o{ TRAVEL_FILES : "books"
    ORGANIZATIONS ||--o{ DOCUMENTS : "generates"
    ORGANIZATIONS ||--o{ SYNC_OPERATIONS : "deduplicates"
```

---

## 3. Detailed Table Specifications & Integrity Constraints

### 3.1 Multi-Tenant & Customization Entities
- **`organizations`**: `id (UUID PK)`, `code (UNIQUE)`, `name_ar`, `name_fr`, `name_en`, `tax_id (NIF)`, `commercial_register (RC)`, `phone`, `email`, `address`, `logo_url`, `default_currency_code (FK -> currencies.code, default 'DZD')`, `default_language ('ar'|'fr'|'en')`, `timezone ('Africa/Algiers')`, `brand_color`, `is_active`, `created_at`, `updated_at`.
- **`business_activities`**: `id (UUID PK)`, `code (UNIQUE: retail, supermarket, clothing, travel_agency, services, warehouse, administration)`, `name_ar`, `name_fr`, `name_en`, `is_system`, `is_active`.
- **`branches`**: `id (UUID PK)`, `organization_id (FK)`, `business_activity_id (FK)`, `code`, `name_ar`, `name_fr`, `name_en`, `address`, `phone`, `is_main`, `is_active`. `UNIQUE(organization_id, code)`.
- **`organization_modules`**: `id (UUID PK)`, `organization_id (FK)`, `module_key (pos, inventory, barcodes, purchases, accounting, cash_register, travel_agency, documents, backups)`, `is_enabled`, `config_json`. `UNIQUE(organization_id, module_key)`.
- **`settings`**: `id (UUID PK)`, `organization_id (FK)`, `branch_id (FK NULL)`, `setting_key`, `setting_value_json`.
- **`custom_fields`**: `id (UUID PK)`, `organization_id (FK)`, `business_activity_id (FK NULL)`, `entity_type ('item'|'customer'|'sale'|'travel_file')`, `field_key`, `label_ar`, `label_fr`, `label_en`, `field_type ('text'|'number'|'date'|'select'|'boolean')`, `options_json`, `is_required`.

### 3.2 Identity, RBAC & Audit Entities
- **`users`**: `id (UUID PK)`, `organization_id (FK)`, `default_branch_id (FK NULL)`, `username`, `email`, `full_name`, `password_hash`, `preferred_language ('ar'|'fr'|'en')`, `is_active`, `is_superuser`, `last_login_at`. `UNIQUE(organization_id, username)`, `UNIQUE(email)`.
- **`roles`**: `id (UUID PK)`, `organization_id (FK NULL for system defaults)`, `code`, `name_ar`, `name_fr`, `name_en`, `description`. Default seeded roles: `super_admin`, `admin`, `manager`, `accountant`, `cashier`, `sales_employee`, `inventory_manager`, `read_only`.
- **`permissions`**: `id (UUID PK)`, `code (UNIQUE, e.g., 'pos.cancel_sale', 'inventory.adjust')`, `module_key`, `description`.
- **`role_permissions`**: Composite association `(role_id, permission_id)`.
- **`user_roles`**: Scoped assignment `id (UUID PK)`, `user_id (FK)`, `role_id (FK)`, `branch_id (FK NULL — null grants org-wide access)`.
- **`audit_logs`**: Append-only security trail: `id (UUID PK)`, `organization_id (FK)`, `branch_id (FK NULL)`, `user_id (FK NULL)`, `action`, `entity_type`, `entity_id`, `before_json`, `after_json`, `ip_address`, `created_at`. Indexed on `(organization_id, created_at DESC)` and `(entity_type, entity_id)`.

### 3.3 Catalog, Multilingual Items & Barcodes
- **`currencies`**: `code (VARCHAR(3) PK, e.g., 'DZD')`, `name_ar`, `name_fr`, `name_en`, `symbol ('دج')`, `decimal_places (2)`, `exchange_rate_to_base NUMERIC(18, 6)`, `is_default`.
- **`units`**: `id (UUID PK)`, `organization_id (FK)`, `code`, `name_ar`, `name_fr`, `name_en`, `allow_decimals`.
- **`item_categories`**: `id (UUID PK)`, `organization_id (FK)`, `parent_id (FK NULL)`, `name_ar`, `name_fr`, `name_en`.
- **`items`**:
  - `id (UUID PK)`, `organization_id (FK)`, `category_id (FK NULL)`, `unit_id (FK NULL)`, `default_supplier_id (FK NULL)`, `business_activity_id (FK NULL)`
  - `item_type ('physical' | 'service' | 'non_stock' | 'package' | 'custom')`
  - `sku`, `primary_barcode`
  - `name_ar`, `name_fr`, `name_en`, `description`
  - `purchase_price NUMERIC(18, 2)`, `selling_price NUMERIC(18, 2)`, `wholesale_price NUMERIC(18, 2)`, `tax_rate NUMERIC(5, 2)`
  - `track_inventory BOOLEAN` (forced `FALSE` for `service` items at service/API layer), `min_stock_level NUMERIC(18, 4)`
  - `image_url`, `custom_attributes_json`, `is_active BOOLEAN`, `version_number INT`.
  - `UNIQUE(organization_id, sku)`.
- **`item_barcodes`**:
  - Supports multiple barcodes per product & prevents duplicate assignments per organization:
  - `id (UUID PK)`, `organization_id (FK)`, `item_id (FK)`, `barcode_value`, `barcode_standard ('EAN13' | 'CODE128')`, `is_internal_generated BOOLEAN`, `is_primary BOOLEAN`.
  - `UNIQUE(organization_id, barcode_value)` + fast B-Tree index for sub-millisecond POS scanning.

### 3.4 Customers & Suppliers
- **`customers`**: `id (UUID PK)`, `organization_id (FK)`, `code`, `full_name`, `phone`, `email`, `address`, `national_id_number`, `category`, `opening_balance NUMERIC(18, 2)`, `current_balance NUMERIC(18, 2)`, `credit_limit NUMERIC(18, 2)`, `notes`, `is_archived BOOLEAN`.
- **`suppliers`**: `id (UUID PK)`, `organization_id (FK)`, `code`, `company_name`, `contact_name`, `phone`, `email`, `address`, `tax_id`, `opening_balance NUMERIC(18, 2)`, `current_balance NUMERIC(18, 2)`, `notes`, `is_archived BOOLEAN`.

### 3.5 Warehousing & Immutable Stock Movement Ledger
- **`warehouses`**: `id (UUID PK)`, `organization_id (FK)`, `branch_id (FK)`, `code`, `name_ar`, `name_fr`, `name_en`, `is_default`, `is_active`.
- **`inventory`**: Current materialized stock balance per `(warehouse_id, item_id)`:
  - `id (UUID PK)`, `organization_id (FK)`, `warehouse_id (FK)`, `item_id (FK)`, `quantity_on_hand NUMERIC(18, 4)`, `reserved_quantity NUMERIC(18, 4)`, `average_cost NUMERIC(18, 4)`.
  - `UNIQUE(warehouse_id, item_id)`.
- **`stock_movements`**: Append-only ledger for every stock change:
  - `id (UUID PK)`, `organization_id (FK)`, `warehouse_id (FK)`, `item_id (FK)`, `movement_type ('entry' | 'sale' | 'purchase' | 'return' | 'transfer_in' | 'transfer_out' | 'adjustment' | 'damaged' | 'expired')`, `quantity_delta NUMERIC(18, 4)`, `balance_after NUMERIC(18, 4)`, `unit_cost NUMERIC(18, 4)`, `reference_type`, `reference_id`, `expiry_date DATE NULL`, `notes`, `created_by_id (FK)`, `created_at`.

### 3.6 POS Sales, Purchases, Payments, Expenses & Cash Registers
- **`cash_registers`**: `id (UUID PK)`, `organization_id (FK)`, `branch_id (FK)`, `code`, `name`, `current_balance NUMERIC(18, 2)`, `is_active`.
- **`cash_sessions`**: `id (UUID PK)`, `organization_id (FK)`, `cash_register_id (FK)`, `user_id (FK)`, `status ('open' | 'closed')`, `opening_balance NUMERIC(18, 2)`, `expected_closing_balance NUMERIC(18, 2)`, `actual_counted_balance NUMERIC(18, 2) NULL`, `difference_amount NUMERIC(18, 2) NULL`, `opened_at`, `closed_at NULL`, `notes`.
- **`cash_transactions`**: `id (UUID PK)`, `organization_id (FK)`, `cash_session_id (FK)`, `transaction_type ('inflow' | 'outflow' | 'sale_payment' | 'expense_payment' | 'transfer')`, `amount NUMERIC(18, 2)`, `reference_type`, `reference_id`, `description`, `created_by_id (FK)`, `created_at`.
- **`sales`**: `id (UUID PK)`, `organization_id (FK)`, `branch_id (FK)`, `warehouse_id (FK NULL)`, `cash_session_id (FK NULL)`, `customer_id (FK NULL — null for walk-in)`, `invoice_number`, `status ('completed' | 'partially_paid' | 'credit' | 'returned' | 'cancelled')`, `subtotal_amount NUMERIC(18, 2)`, `discount_amount NUMERIC(18, 2)`, `tax_amount NUMERIC(18, 2)`, `total_amount NUMERIC(18, 2)`, `paid_amount NUMERIC(18, 2)`, `due_amount NUMERIC(18, 2)`, `currency_code`, `idempotency_key`, `cancelled_by_id (FK NULL)`, `cancel_reason`, `created_by_id (FK)`, `sold_at`. `UNIQUE(organization_id, invoice_number)`, `UNIQUE(organization_id, idempotency_key)`.
- **`sale_items`**: `id (UUID PK)`, `sale_id (FK)`, `item_id (FK)`, `item_name_snapshot`, `quantity NUMERIC(18, 4)`, `unit_price NUMERIC(18, 2)`, `cost_price NUMERIC(18, 2)`, `discount_amount NUMERIC(18, 2)`, `tax_amount NUMERIC(18, 2)`, `line_total NUMERIC(18, 2)`.
- **`purchases`**: `id (UUID PK)`, `organization_id (FK)`, `branch_id (FK)`, `warehouse_id (FK NULL)`, `supplier_id (FK)`, `reference_number`, `status ('draft' | 'ordered' | 'received' | 'partially_paid' | 'paid' | 'returned')`, `subtotal_amount NUMERIC(18, 2)`, `tax_amount NUMERIC(18, 2)`, `total_amount NUMERIC(18, 2)`, `paid_amount NUMERIC(18, 2)`, `due_amount NUMERIC(18, 2)`, `created_by_id (FK)`, `purchased_at`.
- **`purchase_items`**: `id (UUID PK)`, `purchase_id (FK)`, `item_id (FK)`, `quantity NUMERIC(18, 4)`, `unit_cost NUMERIC(18, 2)`, `tax_amount NUMERIC(18, 2)`, `line_total NUMERIC(18, 2)`.
- **`payments`**: Unified receipts/disbursements ledger: `id (UUID PK)`, `organization_id (FK)`, `branch_id (FK)`, `direction ('inbound' | 'outbound')`, `payment_method ('cash' | 'card' | 'bank_transfer' | 'check')`, `amount NUMERIC(18, 2)`, `currency_code`, `customer_id (FK NULL)`, `supplier_id (FK NULL)`, `sale_id (FK NULL)`, `purchase_id (FK NULL)`, `cash_session_id (FK NULL)`, `reference_note`, `created_by_id (FK)`, `paid_at`.
- **`expenses`**: `id (UUID PK)`, `organization_id (FK)`, `branch_id (FK)`, `cash_session_id (FK NULL)`, `category`, `title`, `amount NUMERIC(18, 2)`, `payment_method`, `notes`, `created_by_id (FK)`, `incurred_at`.

### 3.7 Documents, Optional Travel Agency Module & Offline Sync
- **`documents`**: `id (UUID PK)`, `organization_id (FK)`, `document_type ('sale_invoice' | 'purchase_invoice' | 'receipt' | 'statement' | 'barcode_sheet' | 'travel_voucher')`, `language ('ar' | 'fr' | 'en')`, `format_size ('A4' | '80mm' | '58mm' | 'label')`, `reference_type`, `reference_id`, `file_path`, `created_at`.
- **`travel_files`**: Optional Tourism module entity (completely decoupled from retail stock): `id (UUID PK)`, `organization_id (FK)`, `branch_id (FK)`, `customer_id (FK)`, `file_number`, `package_type ('flight' | 'hotel' | 'visa' | 'umrah' | 'hajj' | 'custom_tour')`, `destination`, `passport_number`, `visa_status`, `departure_date`, `return_date`, `ticket_price NUMERIC(18, 2)`, `service_charge NUMERIC(18, 2)`, `total_amount NUMERIC(18, 2)`, `paid_amount NUMERIC(18, 2)`, `reservation_status ('pending' | 'confirmed' | 'ticketed' | 'completed' | 'cancelled')`, `restricted_notes`, `created_by_id (FK)`, `created_at`.
- **`sync_operations`**: Offline queue deduplication registry: `id (UUID PK)`, `organization_id (FK)`, `device_id`, `idempotency_key`, `operation_type`, `status ('applied' | 'conflict' | 'rejected')`, `payload_hash`, `response_json`, `processed_at`. `UNIQUE(organization_id, idempotency_key)`.
