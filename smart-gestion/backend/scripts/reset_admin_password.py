#!/usr/bin/env python3
"""Safe administrator account repair and password reset utility."""

from __future__ import annotations

import argparse
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.db.seed import seed_database
from app.models import User


def main() -> None:
    p = argparse.ArgumentParser(description="Repair or reset SMART GESTION admin password")
    p.add_argument("--username", default="admin")
    p.add_argument("--password", required=True)
    args = p.parse_args()

    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)) is None:
            seed_database(db)
        user = db.scalar(select(User).where(User.username == args.username))
        if not user:
            raise SystemExit(f"User '{args.username}' not found")
        user.password_hash = hash_password(args.password)
        user.is_active = True
        db.commit()
        print(f"Repaired and activated user '{user.username}' (id={user.id}).")


if __name__ == "__main__":
    main()
