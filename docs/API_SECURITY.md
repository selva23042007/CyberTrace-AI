# API Security Hardening

## Implemented Controls

- **Dual Mount Parity:** Endpoints are mounted under both `/api/v1` (versioned baseline) and `/api` (Task 03 path specification) using the same router with zero duplication.
- **Input Validation:** Strict Pydantic v2 validation (`EmailStr`, password strength >= 12 chars with upper/lower/digit, UUID path params, pagination bounds).
- **Request-Size Limit:** Middleware rejects `Content-Length > MAX_REQUEST_BODY_BYTES` (default `2 MiB`) with HTTP `413`.
- **Rate Limiting:** Sliding-window limiter protects `/auth/login`, `/auth/refresh`, `/auth/forgot-password`, and `/auth/reset-password`, returning HTTP `429` + `Retry-After`.
  - **Honest Limitation:** The default `InMemoryRateLimiter` (`rate_limit_distributed: false` reported by `GET /api/health/security`) protects a **single process only**. Multi-replica production deployments must configure a distributed Redis limiter.
- **CSRF Protection:** Cookie-based `/auth/refresh` and `/auth/logout` require matching `cybertrace_csrf` cookie and `X-CSRF-Token` header (`hmac.compare_digest`).
- **HTTP Security Headers:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, `Cache-Control: no-store`, `X-Request-ID`, and `Strict-Transport-Security` in staging/production.
- **CORS & Host Hardening:** Strict origin allowlist (`*` rejected at startup) + `TrustedHostMiddleware`.
- **Production Config Guards:** Staging/production startup fails fast if `APP_DEBUG=true`, placeholder `JWT_SECRET_KEY`, `sqlite` DB URL, `AUTH_COOKIE_SECURE=false`, or `EMAIL_PROVIDER=dev_capture`.
- **Audit Logging:** All auth, session, password, user, and role mutations write to `audit_logs` without ever logging passwords, JWTs, refresh tokens, or reset tokens.

## Required Environment Variables

See `.env.example` for full defaults:
- `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `JWT_ACCESS_TOKEN_EXPIRE_MINUTES`, `JWT_REFRESH_TOKEN_EXPIRE_DAYS`
- `AUTH_COOKIE_SECURE`, `AUTH_COOKIE_SAMESITE`, `AUTH_COOKIE_DOMAIN`, `REFRESH_COOKIE_NAME`, `CSRF_COOKIE_NAME`, `CSRF_HEADER_NAME`
- `PASSWORD_RESET_TOKEN_EXPIRE_MINUTES`, `EMAIL_PROVIDER`, `EMAIL_FROM_ADDRESS`
- `RATE_LIMIT_ENABLED`, `RATE_LIMIT_BACKEND`, `RATE_LIMIT_LOGIN_MAX_ATTEMPTS`, `RATE_LIMIT_LOGIN_WINDOW_SECONDS`, `RATE_LIMIT_REFRESH_MAX_ATTEMPTS`, `RATE_LIMIT_RESET_MAX_ATTEMPTS`
- `MAX_REQUEST_BODY_BYTES`, `CORS_ALLOWED_ORIGINS`, `TRUSTED_HOSTS`
- Frontend: `VITE_API_URL` (falls back to `VITE_API_BASE_URL`, then `/api/v1`)
