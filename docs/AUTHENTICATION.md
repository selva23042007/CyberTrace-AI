# Authentication, MFA & Account Security (`TASK 03`)

See also [AUTHENTICATION_ARCHITECTURE.md](AUTHENTICATION_ARCHITECTURE.md), [RBAC_PERMISSION_MATRIX.md](RBAC_PERMISSION_MATRIX.md), [SESSION_SECURITY.md](SESSION_SECURITY.md), and [API_SECURITY.md](API_SECURITY.md).

## Key Capabilities

- **Argon2id Hashing:** Unique salted Argon2id hashes (`argon2-cffi`) with transparent rehash on policy upgrades.
- **JWT + Session Binding:** Short-lived access tokens (`15 min`) and rotating refresh tokens (`7 days`) signed with explicit algorithm (`HS256`/`HS384`/`HS512`), validated for `iss`, `aud`, `exp`, `nbf`, `jti`, `type`, and database-backed `sid`.
- **Account Lockout (DB-backed):** `login_attempts` tracks failed sign-ins per email; `AUTH_LOCKOUT_MAX_FAILURES` (default `5`) within `AUTH_LOCKOUT_WINDOW_MINUTES` (default `15`) returns `HTTP 429` (`Retry-After`) and logs `auth.account_locked`.
- **Password Reset:** Available at both `/api/auth/forgot-password` + `/api/auth/reset-password` and `/api/auth/password-reset/request` + `/api/auth/password-reset/confirm`. Tokens are single-use, expiring, SHA-256-hashed, and never logged.
- **TOTP MFA (RFC 6238, stdlib-only):**
  - `POST /api/auth/mfa/enroll` generates a 160-bit Base32 secret (returned ONCE), `otpauth://` URI, and 8 single-use SHA-256-hashed recovery codes.
  - Secrets are encrypted at rest in `user_mfa.secret_ciphertext` using a SHA-256-derived keystream + HMAC-SHA256 tag keyed by `JWT_SECRET_KEY`.
  - Replay prevention rejects any TOTP step `<= last_used_step`.
  - `POST /api/auth/mfa/verify` and `POST /api/auth/mfa/disable` are rate-limited (`MFA_RATE_LIMIT_MAX_ATTEMPTS`).
  - `POST /api/users/{user_id}/mfa/reset` is admin-only (`users.manage_roles`), revokes all target sessions, and records `auth.mfa_reset_by_admin`.
- **Nested-Resource Authorization:** `authorize_nested_case_resource()` (`backend/app/api/deps.py`) enforces RBAC permission + active case ownership/membership on nested `conversations`, `messages`, `indicators`, `relationships`, `profiles`, `evidence`, `approvals`, and `reports`, returning non-disclosing `404` on unrelated private cases and logging `security.access_denied`.

## Migration Revision
- `0005_mfa_and_security` (`down_revision = "0004_case_management"`): adds `user_mfa` and `mfa_recovery_codes`.
