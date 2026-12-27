"""Master REST API v1 router aggregating Phases 1 through 10 modules."""


from __future__ import annotations
from fastapi import APIRouter

from app.api.v1 import (
    accounting,
    auth,
    backups,
    barcodes,
    cash_register,
    catalog,
    customers,
    dashboard,
    health,
    inventory,
    license,
    network,
    organizations,
    pos,
    purchases,
    reports,
    settings,
    suppliers,
    sync,
    travel,
    users,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(dashboard.router)
api_router.include_router(settings.router)
api_router.include_router(users.router)
api_router.include_router(organizations.router)
api_router.include_router(catalog.router)
api_router.include_router(barcodes.router)
api_router.include_router(cash_register.router)
api_router.include_router(pos.router)
api_router.include_router(suppliers.router)
api_router.include_router(inventory.router)
api_router.include_router(network.router)
api_router.include_router(license.router)
api_router.include_router(purchases.router)
api_router.include_router(customers.router)
api_router.include_router(accounting.router)
api_router.include_router(reports.router)
api_router.include_router(travel.router)
api_router.include_router(sync.router)
api_router.include_router(backups.router)



