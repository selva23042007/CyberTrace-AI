"""Repositories for auth sessions, reset tokens, login attempts, MFA, and RBAC metadata."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.models.auth import (
    AuthenticationSession,
    LoginAttempt,
    MFARecoveryCode,
    PasswordResetToken,
    UserMFA,
)
from app.models.user import PermissionRecord, Role


class AuthSessionRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, session_id: uuid.UUID) -> AuthenticationSession | None:
        return self._db.get(AuthenticationSession, session_id)

    def get_by_id_for_update(self, session_id: uuid.UUID) -> AuthenticationSession | None:
        """Lock session row on PostgreSQL to serialize concurrent refresh rotations."""
        stmt = select(AuthenticationSession).where(AuthenticationSession.id == session_id)
        if self._db.get_bind().dialect.name == "postgresql":
            stmt = stmt.with_for_update()
        return self._db.scalar(stmt)

    def list_active_for_user(self, user_id: uuid.UUID) -> list[AuthenticationSession]:
        now = datetime.now(UTC)
        stmt = (
            select(AuthenticationSession)
            .where(
                AuthenticationSession.user_id == user_id,
                AuthenticationSession.revoked_at.is_(None),
                AuthenticationSession.expires_at > now,
            )
            .order_by(AuthenticationSession.last_activity_at.desc())
        )
        return list(self._db.scalars(stmt).all())

    def add(self, session: AuthenticationSession) -> AuthenticationSession:
        self._db.add(session)
        self._db.flush()
        return session

    def revoke_all_for_user(
        self,
        *,
        user_id: uuid.UUID,
        reason: str,
        except_session_id: uuid.UUID | None = None,
    ) -> int:
        now = datetime.now(UTC)
        stmt = (
            update(AuthenticationSession)
            .where(
                AuthenticationSession.user_id == user_id,
                AuthenticationSession.revoked_at.is_(None),
            )
            .values(revoked_at=now, revocation_reason=reason)
        )
        if except_session_id is not None:
            stmt = stmt.where(AuthenticationSession.id != except_session_id)
        result = self._db.execute(stmt)
        return int(result.rowcount or 0)

    def cleanup_expired_sessions(self, *, older_than_days: int = 0) -> int:
        """Delete sessions whose expiration passed before the retention cutoff."""
        cutoff = datetime.now(UTC) - timedelta(days=older_than_days)
        result = self._db.execute(
            delete(AuthenticationSession).where(AuthenticationSession.expires_at <= cutoff)
        )
        return int(result.rowcount or 0)


class PasswordResetRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_hash(self, token_hash: str) -> PasswordResetToken | None:
        return self._db.scalar(
            select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
        )

    def add(self, token: PasswordResetToken) -> PasswordResetToken:
        self._db.add(token)
        self._db.flush()
        return token

    def invalidate_active_for_user(self, user_id: uuid.UUID) -> None:
        now = datetime.now(UTC)
        self._db.execute(
            update(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user_id,
                PasswordResetToken.used_at.is_(None),
            )
            .values(used_at=now)
        )


class LoginAttemptRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def record(self, attempt: LoginAttempt) -> LoginAttempt:
        self._db.add(attempt)
        self._db.flush()
        return attempt

    def count_recent_failures(self, *, email: str, window_minutes: int) -> int:
        cutoff = datetime.now(UTC) - timedelta(minutes=window_minutes)
        last_success = self._db.scalar(
            select(func.max(LoginAttempt.attempted_at)).where(
                LoginAttempt.email == email,
                LoginAttempt.succeeded.is_(True),
            )
        )
        effective_cutoff = (
            max(cutoff, last_success) if last_success and last_success.tzinfo else cutoff
        )
        count = self._db.scalar(
            select(func.count())
            .select_from(LoginAttempt)
            .where(
                LoginAttempt.email == email,
                LoginAttempt.succeeded.is_(False),
                LoginAttempt.attempted_at >= effective_cutoff,
            )
        )
        return int(count or 0)


class MFARepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_user_id(self, user_id: uuid.UUID) -> UserMFA | None:
        return self._db.scalar(select(UserMFA).where(UserMFA.user_id == user_id))

    def get_by_user_id_for_update(self, user_id: uuid.UUID) -> UserMFA | None:
        stmt = select(UserMFA).where(UserMFA.user_id == user_id)
        if self._db.get_bind().dialect.name == "postgresql":
            stmt = stmt.with_for_update()
        return self._db.scalar(stmt)

    def upsert(self, record: UserMFA) -> UserMFA:
        self._db.add(record)
        self._db.flush()
        return record

    def replace_recovery_codes(self, user_id: uuid.UUID, code_hashes: list[str]) -> None:
        self._db.execute(delete(MFARecoveryCode).where(MFARecoveryCode.user_id == user_id))
        for code_hash in code_hashes:
            self._db.add(MFARecoveryCode(user_id=user_id, code_hash=code_hash))
        self._db.flush()

    def consume_recovery_code(self, user_id: uuid.UUID, code_hash: str) -> bool:
        record = self._db.scalar(
            select(MFARecoveryCode).where(
                MFARecoveryCode.user_id == user_id,
                MFARecoveryCode.code_hash == code_hash,
                MFARecoveryCode.used_at.is_(None),
            )
        )
        if record is None:
            return False
        record.used_at = datetime.now(UTC)
        self._db.flush()
        return True

    def count_unused_recovery_codes(self, user_id: uuid.UUID) -> int:
        count = self._db.scalar(
            select(func.count())
            .select_from(MFARecoveryCode)
            .where(MFARecoveryCode.user_id == user_id, MFARecoveryCode.used_at.is_(None))
        )
        return int(count or 0)

    def delete_for_user(self, user_id: uuid.UUID) -> None:
        self._db.execute(delete(MFARecoveryCode).where(MFARecoveryCode.user_id == user_id))
        self._db.execute(delete(UserMFA).where(UserMFA.user_id == user_id))


class RolePermissionRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def list_roles(self) -> list[Role]:
        return list(self._db.scalars(select(Role).order_by(Role.name.asc())).all())

    def get_role_by_id(self, role_id: uuid.UUID) -> Role | None:
        return self._db.get(Role, role_id)

    def list_permissions(self) -> list[PermissionRecord]:
        return list(
            self._db.scalars(
                select(PermissionRecord).order_by(PermissionRecord.permission_key.asc())
            ).all()
        )
