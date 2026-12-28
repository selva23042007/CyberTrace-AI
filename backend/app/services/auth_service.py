"""Enterprise authentication, rotating session, password-reset, and user RBAC service."""

from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    AppError,
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    NotFoundError,
    RateLimitError,
)
from app.models.auth import AuthenticationSession, LoginAttempt, PasswordResetToken, UserMFA
from app.models.user import User, UserRole
from app.repositories.auth_repository import (
    AuthSessionRepository,
    LoginAttemptRepository,
    MFARepository,
    PasswordResetRepository,
    RolePermissionRepository,
)
from app.repositories.user_repository import UserRepository
from app.schemas.auth import MFAEnrollResponse, MFAStatusResponse, TokenPairResponse
from app.schemas.user import UserCreateRequest, UserUpdateRequest
from app.security.hashing import sha256_bytes, verify_sha256_digest
from app.security.jwt import (
    create_access_token,
    create_refresh_token,
    decode_and_verify_token,
)
from app.security.password import hash_password, password_needs_rehash, verify_password
from app.security.rbac import PRIVILEGED_ROLES, Permission, has_all_permissions
from app.security.totp import (
    build_otpauth_uri,
    decrypt_mfa_secret,
    encrypt_mfa_secret,
    generate_recovery_codes,
    generate_totp_secret,
    verify_totp_code,
)
from app.services.audit_service import AuditService
from app.services.email_service import build_email_provider


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize SQLite naive datetimes back to timezone-aware UTC."""
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _hash_token(raw_token: str) -> str:
    return sha256_bytes(raw_token.encode("utf-8"))


class AuthService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._settings = get_settings()
        self._users = UserRepository(db)
        self._sessions = AuthSessionRepository(db)
        self._resets = PasswordResetRepository(db)
        self._attempts = LoginAttemptRepository(db)
        self._mfa = MFARepository(db)
        self._roles = RolePermissionRepository(db)
        self._audit = AuditService(db)

    def authenticate(
        self,
        *,
        email: str,
        password: str,
        totp_code: str | None = None,
        recovery_code: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> tuple[User, TokenPairResponse]:
        normalized_email = email.strip().lower()
        truncated_ua = (user_agent or "")[:255] or None

        # Progressive DB-backed account lockout protection.
        recent_failures = self._attempts.count_recent_failures(
            email=normalized_email,
            window_minutes=self._settings.auth_lockout_window_minutes,
        )
        if recent_failures >= self._settings.auth_lockout_max_failures:
            self._audit.record(
                action="auth.account_locked",
                outcome="denied",
                actor_email=normalized_email,
                ip_address=ip_address,
                user_agent=truncated_ua,
                metadata={"recent_failures": recent_failures},
            )
            self._db.commit()
            raise RateLimitError(
                "Account temporarily locked due to repeated failed sign-in attempts.",
                retry_after_seconds=self._settings.auth_lockout_window_minutes * 60,
            )

        user = self._users.get_by_email(normalized_email)

        if user is None or not verify_password(password, user.password_hash):
            self._attempts.record(
                LoginAttempt(
                    email=normalized_email,
                    user_id=user.id if user else None,
                    ip_address=ip_address,
                    user_agent=truncated_ua,
                    succeeded=False,
                    failure_reason="invalid_credentials",
                )
            )
            self._audit.record(
                action="auth.login",
                outcome="failure",
                actor_user_id=user.id if user else None,
                actor_email=normalized_email,
                ip_address=ip_address,
                user_agent=truncated_ua,
                description="Authentication failed (generic error returned).",
            )
            self._db.commit()
            raise AuthenticationError("Invalid email or password.")

        if not user.is_active:
            self._attempts.record(
                LoginAttempt(
                    email=normalized_email,
                    user_id=user.id,
                    ip_address=ip_address,
                    user_agent=truncated_ua,
                    succeeded=False,
                    failure_reason="account_disabled",
                )
            )
            self._audit.record(
                action="auth.login",
                outcome="denied",
                actor_user_id=user.id,
                actor_email=user.email,
                ip_address=ip_address,
                user_agent=truncated_ua,
                description="Disabled account attempted sign-in.",
            )
            self._db.commit()
            raise AuthenticationError("Invalid email or password.")

        if password_needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)

        # Enforce TOTP MFA / single-use recovery code if enabled on account.
        mfa_record = self._mfa.get_by_user_id_for_update(user.id)
        if mfa_record is not None and mfa_record.is_enabled:
            mfa_ok = False
            if totp_code:
                secret = decrypt_mfa_secret(mfa_record.secret_ciphertext)
                matched_step = verify_totp_code(
                    secret,
                    totp_code,
                    last_used_step=mfa_record.last_used_step,
                )
                if matched_step is not None:
                    mfa_record.last_used_step = matched_step
                    mfa_ok = True
            elif recovery_code:
                normalized_rc = recovery_code.strip().upper()
                mfa_ok = self._mfa.consume_recovery_code(user.id, _hash_token(normalized_rc))

            if not mfa_ok:
                self._attempts.record(
                    LoginAttempt(
                        email=normalized_email,
                        user_id=user.id,
                        ip_address=ip_address,
                        user_agent=truncated_ua,
                        succeeded=False,
                        failure_reason="mfa_failed",
                    )
                )
                self._audit.record(
                    action="auth.mfa_challenge_failed",
                    outcome="failure",
                    actor_user_id=user.id,
                    actor_email=user.email,
                    ip_address=ip_address,
                    user_agent=truncated_ua,
                )
                self._db.commit()
                raise AuthenticationError("MFA verification required or invalid code.")

        now = datetime.now(UTC)
        user.last_login_at = now

        # Create persistent session with hashed refresh token (never store raw token).
        session_id = uuid.uuid4()
        refresh_token, _, refresh_exp = create_refresh_token(
            user_id=user.id, session_id=session_id
        )
        access_token, expires_in = create_access_token(
            user_id=user.id,
            roles=user.role_names,
            session_id=session_id,
        )
        csrf_token = secrets.token_urlsafe(32)

        session_record = AuthenticationSession(
            id=session_id,
            user_id=user.id,
            refresh_token_hash=_hash_token(refresh_token),
            created_at=now,
            last_activity_at=now,
            expires_at=refresh_exp,
            ip_address=ip_address,
            user_agent=truncated_ua,
        )
        self._sessions.add(session_record)
        self._attempts.record(
            LoginAttempt(
                email=normalized_email,
                user_id=user.id,
                ip_address=ip_address,
                user_agent=truncated_ua,
                succeeded=True,
            )
        )
        self._audit.record(
            action="auth.login",
            outcome="success",
            actor_user_id=user.id,
            actor_email=user.email,
            resource_type="authentication_session",
            resource_id=str(session_id),
            ip_address=ip_address,
            user_agent=truncated_ua,
            description="User signed in and session established.",
        )
        self._db.commit()
        return user, TokenPairResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=expires_in,
            session_id=session_id,
            csrf_token=csrf_token,
        )

    def refresh(
        self,
        *,
        refresh_token: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> TokenPairResponse:
        payload = decode_and_verify_token(refresh_token, expected_type="refresh")
        if payload.session_id is None:
            raise AuthenticationError("Refresh token missing session identifier.")

        session_id = uuid.UUID(payload.session_id)
        session_record = self._sessions.get_by_id_for_update(session_id)
        now = datetime.now(UTC)

        if session_record is None or str(session_record.user_id) != payload.subject:
            raise AuthenticationError("Authentication session not found.")

        if session_record.revoked_at is not None:
            raise AuthenticationError("Authentication session has been revoked.")

        if _ensure_utc(session_record.expires_at) <= now:
            session_record.revoked_at = now
            session_record.revocation_reason = "expired"
            self._db.commit()
            raise AuthenticationError("Authentication session has expired.")

        presented_hash = _hash_token(refresh_token)
        if not verify_sha256_digest(presented_hash, session_record.refresh_token_hash):
            # Refresh-token reuse detected: revoke session immediately!
            session_record.revoked_at = now
            session_record.revocation_reason = "refresh_token_reuse_detected"
            self._audit.record(
                action="auth.refresh_reuse_detected",
                outcome="denied",
                actor_user_id=session_record.user_id,
                resource_type="authentication_session",
                resource_id=str(session_record.id),
                ip_address=ip_address,
                user_agent=user_agent,
                description="Reused refresh token detected; session revoked.",
            )
            self._db.commit()
            raise AuthenticationError("Refresh token reuse detected. Session revoked.")

        user = self._users.get_by_id(session_record.user_id)
        if user is None or not user.is_active:
            session_record.revoked_at = now
            session_record.revocation_reason = "user_disabled"
            self._db.commit()
            raise AuthenticationError("Account is unavailable or disabled.")

        # Rotate refresh token and extend session activity.
        new_refresh, _, new_exp = create_refresh_token(user_id=user.id, session_id=session_id)
        new_access, expires_in = create_access_token(
            user_id=user.id,
            roles=user.role_names,
            session_id=session_id,
        )
        session_record.refresh_token_hash = _hash_token(new_refresh)
        session_record.last_activity_at = now
        session_record.expires_at = new_exp

        self._audit.record(
            action="auth.token_refresh",
            outcome="success",
            actor_user_id=user.id,
            actor_email=user.email,
            resource_type="authentication_session",
            resource_id=str(session_id),
            ip_address=ip_address,
            user_agent=user_agent,
            description="Rotated refresh token and issued new access token.",
        )
        self._db.commit()
        return TokenPairResponse(
            access_token=new_access,
            refresh_token=new_refresh,
            expires_in=expires_in,
            session_id=session_id,
            csrf_token=secrets.token_urlsafe(32),
        )

    def revoke_session(
        self,
        *,
        session_id: uuid.UUID,
        actor: User,
        reason: str = "user_revoked",
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        session_record = self._sessions.get_by_id(session_id)
        if session_record is None:
            raise NotFoundError("Session not found.")
        if session_record.user_id != actor.id and not has_all_permissions(
            actor.role_names, (Permission.USERS_MANAGE_ROLES,)
        ):
            raise AuthorizationError("Cannot revoke another user's session.")

        if session_record.revoked_at is None:
            session_record.revoked_at = datetime.now(UTC)
            session_record.revocation_reason = reason

        self._audit.record(
            action="auth.session_revoked",
            outcome="success",
            actor_user_id=actor.id,
            actor_email=actor.email,
            resource_type="authentication_session",
            resource_id=str(session_id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"reason": reason},
        )
        self._db.commit()

    def logout_all(
        self,
        *,
        actor: User,
        except_session_id: uuid.UUID | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> int:
        count = self._sessions.revoke_all_for_user(
            user_id=actor.id,
            reason="logout_all",
            except_session_id=except_session_id,
        )
        self._audit.record(
            action="auth.logout_all",
            outcome="success",
            actor_user_id=actor.id,
            actor_email=actor.email,
            resource_type="user",
            resource_id=str(actor.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"revoked_sessions": count, "kept_current": except_session_id is not None},
        )
        self._db.commit()
        return count

    def list_user_sessions(self, user_id: uuid.UUID) -> list[AuthenticationSession]:
        return self._sessions.list_active_for_user(user_id)

    def cleanup_expired_sessions(self, *, actor: User, older_than_days: int = 0) -> int:
        deleted = self._sessions.cleanup_expired_sessions(older_than_days=older_than_days)
        self._audit.record(
            action="auth.sessions_cleanup",
            actor_user_id=actor.id,
            actor_email=actor.email,
            metadata={"deleted_sessions": deleted, "older_than_days": older_than_days},
        )
        self._db.commit()
        return deleted

    def get_mfa_status(self, user_id: uuid.UUID) -> MFAStatusResponse:
        record = self._mfa.get_by_user_id(user_id)
        if record is None:
            return MFAStatusResponse(is_enabled=False, remaining_recovery_codes=0)
        return MFAStatusResponse(
            is_enabled=record.is_enabled,
            enrolled_at=record.enrolled_at,
            verified_at=record.verified_at,
            remaining_recovery_codes=self._mfa.count_unused_recovery_codes(user_id),
        )

    def enroll_mfa(
        self,
        *,
        user: User,
        ip_address: str | None = None,
    ) -> MFAEnrollResponse:
        existing = self._mfa.get_by_user_id(user.id)
        if existing is not None and existing.is_enabled:
            raise ConflictError("MFA is already enabled on this account.")

        secret = generate_totp_secret()
        encrypted = encrypt_mfa_secret(secret)
        recovery_codes = generate_recovery_codes(8)

        if existing is None:
            self._mfa.upsert(
                UserMFA(
                    user_id=user.id,
                    secret_ciphertext=encrypted,
                    is_enabled=False,
                    last_used_step=None,
                )
            )
        else:
            existing.secret_ciphertext = encrypted
            existing.is_enabled = False
            existing.last_used_step = None
            existing.verified_at = None

        self._mfa.replace_recovery_codes(user.id, [_hash_token(c) for c in recovery_codes])
        self._audit.record(
            action="auth.mfa_enrolled",
            actor_user_id=user.id,
            actor_email=user.email,
            resource_type="user_mfa",
            resource_id=str(user.id),
            ip_address=ip_address,
            description="MFA enrollment initiated (awaiting verification).",
        )
        self._db.commit()
        return MFAEnrollResponse(
            secret=secret,
            otpauth_uri=build_otpauth_uri(
                secret=secret,
                account_email=user.email,
                issuer=self._settings.mfa_issuer,
            ),
            recovery_codes=recovery_codes,
        )

    def verify_and_enable_mfa(
        self,
        *,
        user: User,
        totp_code: str,
        ip_address: str | None = None,
    ) -> None:
        record = self._mfa.get_by_user_id_for_update(user.id)
        if record is None:
            raise NotFoundError("MFA enrollment not initiated.")

        secret = decrypt_mfa_secret(record.secret_ciphertext)
        matched_step = verify_totp_code(
            secret,
            totp_code,
            last_used_step=record.last_used_step,
        )
        if matched_step is None:
            raise AuthenticationError("Invalid or replayed TOTP verification code.")

        record.last_used_step = matched_step
        record.is_enabled = True
        record.verified_at = datetime.now(UTC)
        self._audit.record(
            action="auth.mfa_enabled",
            actor_user_id=user.id,
            actor_email=user.email,
            resource_type="user_mfa",
            resource_id=str(user.id),
            ip_address=ip_address,
        )
        self._db.commit()

    def disable_mfa(
        self,
        *,
        user: User,
        current_password: str,
        totp_code: str | None = None,
        recovery_code: str | None = None,
        ip_address: str | None = None,
    ) -> None:
        if not verify_password(current_password, user.password_hash):
            raise AuthenticationError("Current password is incorrect.")
        record = self._mfa.get_by_user_id_for_update(user.id)
        if record is None or not record.is_enabled:
            raise NotFoundError("MFA is not enabled on this account.")

        verified = False
        if totp_code:
            secret = decrypt_mfa_secret(record.secret_ciphertext)
            matched_step = verify_totp_code(
                secret, totp_code, last_used_step=record.last_used_step
            )
            if matched_step is not None:
                verified = True
        elif recovery_code:
            verified = self._mfa.consume_recovery_code(
                user.id, _hash_token(recovery_code.strip().upper())
            )
        if not verified:
            raise AuthenticationError("Valid TOTP or recovery code required to disable MFA.")

        self._mfa.delete_for_user(user.id)
        self._audit.record(
            action="auth.mfa_disabled",
            actor_user_id=user.id,
            actor_email=user.email,
            resource_type="user_mfa",
            resource_id=str(user.id),
            ip_address=ip_address,
        )
        self._db.commit()

    def admin_reset_mfa(
        self,
        *,
        target_user_id: uuid.UUID,
        actor: User,
        ip_address: str | None = None,
    ) -> None:
        target = self._users.get_by_id(target_user_id)
        if target is None:
            raise NotFoundError("User not found.")
        self._mfa.delete_for_user(target.id)
        self._sessions.revoke_all_for_user(user_id=target.id, reason="mfa_reset_by_admin")
        self._audit.record(
            action="auth.mfa_reset_by_admin",
            actor_user_id=actor.id,
            actor_email=actor.email,
            resource_type="user_mfa",
            resource_id=str(target.id),
            ip_address=ip_address,
        )
        self._db.commit()

    def change_password(
        self,
        *,
        user: User,
        current_password: str,
        new_password: str,
        current_session_id: uuid.UUID | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        if not verify_password(current_password, user.password_hash):
            self._audit.record(
                action="auth.password_change",
                outcome="failure",
                actor_user_id=user.id,
                actor_email=user.email,
                ip_address=ip_address,
                user_agent=user_agent,
                description="Current password verification failed.",
            )
            self._db.commit()
            raise AuthenticationError("Current password is incorrect.")

        user.password_hash = hash_password(new_password)
        revoked = self._sessions.revoke_all_for_user(
            user_id=user.id,
            reason="password_changed",
            except_session_id=current_session_id,
        )
        self._audit.record(
            action="auth.password_change",
            outcome="success",
            actor_user_id=user.id,
            actor_email=user.email,
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"revoked_other_sessions": revoked},
        )
        self._db.commit()

    def request_password_reset(
        self,
        *,
        email: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        """Create a single-use reset token without revealing whether the account exists."""
        normalized_email = email.strip().lower()
        user = self._users.get_by_email(normalized_email)
        if user is None or not user.is_active:
            self._audit.record(
                action="auth.password_reset_requested",
                outcome="ignored",
                actor_email=normalized_email,
                ip_address=ip_address,
                user_agent=user_agent,
                description="Password reset requested for unknown/inactive account.",
            )
            self._db.commit()
            return

        self._resets.invalidate_active_for_user(user.id)
        raw_token = secrets.token_urlsafe(32)
        expires_minutes = self._settings.password_reset_token_expire_minutes
        record = PasswordResetToken(
            user_id=user.id,
            token_hash=_hash_token(raw_token),
            expires_at=datetime.now(UTC) + timedelta(minutes=expires_minutes),
            requested_ip=ip_address,
        )
        self._resets.add(record)
        self._audit.record(
            action="auth.password_reset_requested",
            outcome="success",
            actor_user_id=user.id,
            actor_email=user.email,
            resource_type="password_reset_token",
            resource_id=str(record.id),
            ip_address=ip_address,
            user_agent=user_agent,
            description="Single-use password reset token issued.",
        )
        self._db.commit()

        email_provider = build_email_provider(self._settings)
        email_provider.send_password_reset(
            recipient=user.email,
            reset_token=raw_token,
            expires_minutes=expires_minutes,
        )

    def reset_password(
        self,
        *,
        raw_token: str,
        new_password: str,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        token_record = self._resets.get_by_hash(_hash_token(raw_token))
        now = datetime.now(UTC)
        if (
            token_record is None
            or token_record.used_at is not None
            or _ensure_utc(token_record.expires_at) <= now
        ):
            raise AuthenticationError("Invalid or expired password reset token.")

        user = self._users.get_by_id(token_record.user_id)
        if user is None or not user.is_active:
            raise AuthenticationError("Invalid or expired password reset token.")

        token_record.used_at = now
        user.password_hash = hash_password(new_password)
        revoked = self._sessions.revoke_all_for_user(
            user_id=user.id,
            reason="password_reset",
        )
        self._audit.record(
            action="auth.password_reset_completed",
            outcome="success",
            actor_user_id=user.id,
            actor_email=user.email,
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"revoked_sessions": revoked},
        )
        self._db.commit()

    def create_user(
        self,
        *,
        request: UserCreateRequest,
        actor: User,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> User:
        normalized_email = request.email.strip().lower()
        if self._users.get_by_email(normalized_email) is not None:
            raise ConflictError("A user with this email address already exists.")

        requested_roles = sorted(set(request.roles))
        # Prevent non-admin privilege escalation.
        if (PRIVILEGED_ROLES & set(requested_roles)) and (
            "admin" not in actor.role_names
        ):
            raise AuthorizationError("Only administrators may assign privileged roles.")

        roles = self._users.get_roles_by_names(requested_roles)
        found_names = {r.name for r in roles}
        missing = [name for name in requested_roles if name not in found_names]
        if missing:
            raise AppError(f"Unknown role(s): {', '.join(missing)}", code="INVALID_ROLE")

        user = User(
            email=normalized_email,
            full_name=request.full_name.strip(),
            password_hash=hash_password(request.password),
            is_active=request.is_active,
            is_verified=False,
        )
        self._users.add(user)
        for role in roles:
            self._db.add(UserRole(user_id=user.id, role_id=role.id, assigned_by=actor.id))

        self._audit.record(
            action="users.create",
            outcome="success",
            actor_user_id=actor.id,
            actor_email=actor.email,
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"assigned_roles": requested_roles},
        )
        self._db.commit()
        self._db.refresh(user)
        return user

    def update_user(
        self,
        *,
        user_id: uuid.UUID,
        payload: UserUpdateRequest,
        actor: User,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> User:
        user = self._users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found.")
        changes: dict[str, object] = {}
        if payload.full_name is not None:
            user.full_name = payload.full_name.strip()
            changes["full_name"] = user.full_name
        if payload.is_verified is not None:
            user.is_verified = payload.is_verified
            changes["is_verified"] = user.is_verified
        self._audit.record(
            action="users.update",
            actor_user_id=actor.id,
            actor_email=actor.email,
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata=changes,
        )
        self._db.commit()
        self._db.refresh(user)
        return user

    def set_user_active_status(
        self,
        *,
        user_id: uuid.UUID,
        is_active: bool,
        actor: User,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> User:
        user = self._users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found.")
        if user.id == actor.id and not is_active:
            raise AppError("Administrators cannot disable their own account.", code="SELF_DISABLE")

        user.is_active = is_active
        revoked = 0
        if not is_active:
            revoked = self._sessions.revoke_all_for_user(
                user_id=user.id, reason="account_disabled"
            )
        self._audit.record(
            action="users.status_change",
            actor_user_id=actor.id,
            actor_email=actor.email,
            resource_type="user",
            resource_id=str(user.id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"is_active": is_active, "revoked_sessions": revoked},
        )
        self._db.commit()
        self._db.refresh(user)
        return user

    def assign_role(
        self,
        *,
        user_id: uuid.UUID,
        role_id: uuid.UUID,
        actor: User,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> User:
        user = self._users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found.")
        role = self._roles.get_role_by_id(role_id)
        if role is None:
            raise NotFoundError("Role not found.")
        if role.name in PRIVILEGED_ROLES and "admin" not in actor.role_names:
            raise AuthorizationError("Only administrators may assign privileged roles.")

        existing = self._db.scalar(
            select(UserRole).where(UserRole.user_id == user_id, UserRole.role_id == role_id)
        )
        if existing is None:
            self._db.add(UserRole(user_id=user_id, role_id=role_id, assigned_by=actor.id))
            self._audit.record(
                action="users.role_assigned",
                actor_user_id=actor.id,
                actor_email=actor.email,
                resource_type="user",
                resource_id=str(user_id),
                ip_address=ip_address,
                user_agent=user_agent,
                metadata={"role": role.name},
            )
            self._db.commit()
            self._db.refresh(user)
        return user

    def remove_role(
        self,
        *,
        user_id: uuid.UUID,
        role_id: uuid.UUID,
        actor: User,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> User:
        user = self._users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found.")
        role = self._roles.get_role_by_id(role_id)
        if role is None:
            raise NotFoundError("Role not found.")
        if role.name in PRIVILEGED_ROLES and "admin" not in actor.role_names:
            raise AuthorizationError("Only administrators may remove privileged roles.")

        existing = self._db.scalar(
            select(UserRole).where(UserRole.user_id == user_id, UserRole.role_id == role_id)
        )
        if existing is None:
            raise NotFoundError("Role assignment not found.")
        self._db.delete(existing)
        self._audit.record(
            action="users.role_removed",
            actor_user_id=actor.id,
            actor_email=actor.email,
            resource_type="user",
            resource_id=str(user_id),
            ip_address=ip_address,
            user_agent=user_agent,
            metadata={"role": role.name},
        )
        self._db.commit()
        self._db.refresh(user)
        return user
