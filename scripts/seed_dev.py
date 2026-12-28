"""Explicit opt-in development seed script for CyberTrace AI.

Seeds baseline RBAC roles, permissions, role_permissions, and (ONLY when
BOOTSTRAP_ADMIN_EMAIL and BOOTSTRAP_ADMIN_PASSWORD are provided via env vars)
creates an initial administrator account using Argon2id hashing.

Refuses to run when APP_ENV=production unless --allow-production is passed.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.database.session import SessionLocal  # noqa: E402
from app.models.user import PermissionRecord, Role, User  # noqa: E402
from app.security.password import hash_password  # noqa: E402
from app.security.rbac import (  # noqa: E402
    DEFAULT_ROLE_DEFINITIONS,
    PERMISSION_DESCRIPTIONS,
    Permission,
    ROLE_PERMISSIONS,
)


def seed_roles_and_bootstrap_admin(allow_production: bool = False) -> None:
    settings = get_settings()
    if settings.app_env == "production" and not allow_production:
        raise RuntimeError(
            "Refusing to run dev seed in production environment. "
            "Pass --allow-production only for controlled initial bootstrap."
        )

    with SessionLocal() as db:
        perm_map: dict[Permission, PermissionRecord] = {}
        for perm in Permission:
            record = db.scalar(
                select(PermissionRecord).where(PermissionRecord.permission_key == perm.value)
            )
            if record is None:
                record = PermissionRecord(
                    permission_key=perm.value,
                    description=PERMISSION_DESCRIPTIONS.get(perm, ""),
                )
                db.add(record)
                db.flush()
            perm_map[perm] = record

        role_map: dict[str, Role] = {}
        for name, description in DEFAULT_ROLE_DEFINITIONS.items():
            role = db.scalar(select(Role).where(Role.name == name))
            if role is None:
                role = Role(name=name, description=description, is_system=True)
                db.add(role)
                db.flush()
            existing_perm_ids = {p.id for p in role.permissions}
            for perm in ROLE_PERMISSIONS.get(name, frozenset()):
                perm_record = perm_map[perm]
                if perm_record.id not in existing_perm_ids:
                    role.permissions.append(perm_record)
            role_map[name] = role

        admin_email = os.getenv("BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
        admin_password = os.getenv("BOOTSTRAP_ADMIN_PASSWORD", "")
        admin_full_name = os.getenv("BOOTSTRAP_ADMIN_FULL_NAME", "Platform Administrator").strip()

        if admin_email and admin_password:
            if len(admin_password) < 12:
                raise ValueError("BOOTSTRAP_ADMIN_PASSWORD must be at least 12 characters long.")
            existing = db.scalar(select(User).where(User.email == admin_email))
            if existing is None:
                admin = User(
                    email=admin_email,
                    full_name=admin_full_name,
                    password_hash=hash_password(admin_password),
                    is_active=True,
                    is_verified=True,
                )
                admin.roles.append(role_map["admin"])
                db.add(admin)
                print(f"Created bootstrap admin user: {admin_email}")
            else:
                print(f"Bootstrap admin user already exists: {admin_email}")
        else:
            print("No BOOTSTRAP_ADMIN_EMAIL/PASSWORD provided; seeded RBAC metadata only.")

        db.commit()
        print("Seeded permissions:", len(perm_map))
        print("Seeded roles:", ", ".join(sorted(role_map.keys())))


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed CyberTrace AI baseline RBAC metadata.")
    parser.add_argument(
        "--allow-production",
        action="store_true",
        help="Explicitly allow running in APP_ENV=production.",
    )
    args = parser.parse_args()
    seed_roles_and_bootstrap_admin(allow_production=args.allow_production)


if __name__ == "__main__":
    main()
