"""User and Role data-access repository."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.user import Role, User


class UserRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self._db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        normalized = email.strip().lower()
        return self._db.scalar(select(User).where(User.email == normalized))

    def get_roles_by_names(self, role_names: list[str]) -> list[Role]:
        if not role_names:
            return []
        stmt = select(Role).where(Role.name.in_(role_names))
        return list(self._db.scalars(stmt).all())

    def list_paginated(self, *, page: int, page_size: int) -> tuple[list[User], int]:
        total = self._db.scalar(select(func.count()).select_from(User)) or 0
        stmt = (
            select(User)
            .order_by(User.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self._db.scalars(stmt).all()), int(total)

    def add(self, user: User) -> User:
        self._db.add(user)
        self._db.flush()
        return user
