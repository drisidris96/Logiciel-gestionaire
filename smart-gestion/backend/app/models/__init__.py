"""Central SQLAlchemy model registry imported by Alembic for full schema metadata discovery."""

from app.models.base import Base
from app.models.cash import CashRegister, CashSession, CashTransaction
from app.models.catalog import Currency, Item, ItemBarcode, ItemCategory, Unit
from app.models.inventory import Inventory, StockMovement, Warehouse
from app.models.operations import Document, SyncOperation, TravelFile
from app.models.organization import (
    Branch,
    BusinessActivity,
    CustomField,
    Organization,
    OrganizationModule,
    Setting,
)
from app.models.partners import Customer, Supplier
from app.models.transactions import (
    Expense,
    Payment,
    Purchase,
    PurchaseItem,
    Sale,
    SaleItem,
)
from app.models.user import AuditLog, Permission, Role, RolePermission, User, UserRole

__all__ = [
    "Base",
    "AuditLog",
    "Branch",
    "BusinessActivity",
    "CashRegister",
    "CashSession",
    "CashTransaction",
    "Currency",
    "CustomField",
    "Customer",
    "Document",
    "Expense",
    "Inventory",
    "Item",
    "ItemBarcode",
    "ItemCategory",
    "Organization",
    "OrganizationModule",
    "Payment",
    "Permission",
    "Purchase",
    "PurchaseItem",
    "Role",
    "RolePermission",
    "Sale",
    "SaleItem",
    "Setting",
    "StockMovement",
    "Supplier",
    "SyncOperation",
    "TravelFile",
    "Unit",
    "User",
    "UserRole",
    "Warehouse",
]
