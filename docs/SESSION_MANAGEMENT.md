# Session Management

## Table: `authentication_sessions`

| Column | Purpose |
| --- | --- |
| `id (UUID PK)` | Session identifier embedded in JWT `sid` claim |
| `user_id (FK -> users.id)` | Owning operator account |
| `refresh_token_hash (CHAR/VARCHAR 64)` | SHA-256 hash of the **current** active refresh token |
| `created_at` | Session creation UTC timestamp |
| `last_activity_at` | Updated on every refresh rotation |
| `expires_at` | Rolling expiration UTC timestamp |
| `revoked_at` | Set on logout, reuse detection, password reset, or admin disable |
| `revocation_reason` | e.g., `user_logout`, `logout_all`, `refresh_token_reuse_detected`, `password_changed`, `password_reset`, `account_disabled` |
| `ip_address` / `user_agent` | Client telemetry (truncated to 64 / 255 chars) |

## Enforcement Rules

- Multiple concurrent sessions per user are supported.
- Every protected request validates BOTH the JWT signature/expiry AND that the `sid` row in `authentication_sessions` exists, belongs to `sub`, is unexpired, and has `revoked_at IS NULL`.
- `POST /api/auth/logout` revokes the current session and clears auth cookies.
- `POST /api/auth/logout-all?keep_current=true` revokes all other active sessions.
- `DELETE /api/auth/sessions/{session_id}` allows revoking an individual session (own session, or admin override).
- Changing a password revokes all *other* sessions; completing a password reset or disabling an account revokes **all** sessions immediately.
- Frontend stores access tokens strictly in React memory (`never localStorage`).
