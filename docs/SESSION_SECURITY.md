# Session Security & Refresh-Token Lifecycle

## Storage (`authentication_sessions`)
- Raw refresh tokens are **never** stored in PostgreSQL; only SHA-256 `refresh_token_hash` values are persisted.
- Every protected request checks both JWT signature/expiry and that `sid` in `authentication_sessions` exists, belongs to `sub`, is unexpired, and has `revoked_at IS NULL`.

## Transactional Rotation & Concurrency
- `AuthService.refresh()` acquires a PostgreSQL row-level lock (`SELECT ... FOR UPDATE` via `AuthSessionRepository.get_by_id_for_update()`) before comparing hashes.
- Concurrent requests presenting the same refresh token serialize cleanly: the first rotates `refresh_token_hash`, and the second detects a hash mismatch (**replay / reuse detected**), revokes the session (`revocation_reason='refresh_token_reuse_detected'`), logs `auth.refresh_reuse_detected`, and returns `HTTP 401`.

## Session Management Endpoints
- `GET /api/auth/sessions` — list active sessions with `is_current` flag.
- `DELETE /api/auth/sessions/{session_id}` — revoke individual session.
- `POST /api/auth/logout` — revoke current session & clear HttpOnly cookies (CSRF enforced).
- `POST /api/auth/logout-all?keep_current=true|false` — revoke all (or all other) sessions.
- `POST /api/auth/sessions/cleanup?older_than_days=0` — admin-only expired session purge.

## Cookie & CSRF Strategy
- Browser refresh cookies use `HttpOnly`, configurable `SameSite` (`lax`/`strict`), and `Secure=true` enforced in staging/production.
- State-changing cookie-authenticated requests (`/refresh`, `/logout`) require a matching `X-CSRF-Token` header (`hmac.compare_digest`).
