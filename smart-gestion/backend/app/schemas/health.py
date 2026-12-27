"""Pydantic schemas for system & database health endpoint."""


from __future__ import annotations
from datetime import datetime
from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    database_status: str
    database_engine: str
    offline_lan_ready: bool
    default_currency: str
    default_currency_symbol: str
    default_language: str
    timezone: str
    server_time_utc: datetime
