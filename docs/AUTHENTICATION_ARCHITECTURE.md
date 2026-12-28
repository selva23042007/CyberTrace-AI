# Authentication Architecture — CyberTrace AI

## 1. Overview

CyberTrace AI uses **Argon2id** password hashing, **short-lived JWT access tokens** (`15 min`), **rotating refresh tokens** (`7 days`) backed by **persistent PostgreSQL sessions**, **HttpOnly refresh cookies** with **double-submit CSRF protection**, and **deny-by-default server-side RBAC**.

Raw refresh tokens and password-reset tokens are **never** stored in PostgreSQL or written to logs — only SHA-256 hashes are persisted.

## 2. Login Lifecycle

```mermaid
sequenceDiagram
    actor User
    participant FE as React SPA
    participant API as FastAPI /api/auth/login
    participant RL as Rate Limiter
    participant DB as PostgreSQL

    User->>FE: Submit email + password
    FE->>API: POST /api/auth/login (credentials: include)
    API->>RL: Check login:<ip> window
    API->>DB: Lookup normalized email
    API->>API: Verify Argon2id hash (generic 401 on fail/disabled)
    API->>DB: Insert login_attempts + authentication_sessions (SHA-256 refresh hash)
    API->>DB: Append audit_logs (auth.login)
    API-->>FE: 200 {access_token, refresh_token, session_id} + Set-Cookie(HttpOnly refresh, csrf)
    FE->>FE: Hold access_token in memory only (never localStorage)
```

## 3. Refresh-Token Rotation & Reuse Detection

```mermaid
sequenceDiagram
    participant Client
    participant API as FastAPI /api/auth/refresh
    participant DB as PostgreSQL

    Client->>API: POST /api/auth/refresh (JSON body OR HttpOnly cookie + X-CSRF-Token)
    API->>API: Verify JWT signature, iss, aud, exp, type="refresh", sid
    API->>DB: Load authentication_sessions by sid
    alt Session missing / revoked / expired
        API-->>Client: 401 Unauthorized
    else Presented token SHA-256 != stored refresh_token_hash
        API->>DB: Revoke session (reason=refresh_token_reuse_detected)
        API->>DB: Append audit_logs (auth.refresh_reuse_detected)
        API-->>Client: 401 Refresh token reuse detected
    else Valid current refresh token
        API->>DB: Rotate refresh_token_hash, update last_activity_at, extend expires_at
        API->>DB: Append audit_logs (auth.token_refresh)
        API-->>Client: 200 new access_token + rotated refresh_token + cookies
    end
```

## 4. Password Reset Workflow

1. `POST /api/auth/forgot-password` always returns a generic `200` message regardless of whether the email exists (prevents user enumeration).
2. For active users, existing unused tokens are invalidated, a CSPRNG token is generated, its **SHA-256 hash** is stored in `password_reset_tokens` with expiration (`30 min` default), and `EmailProvider.send_password_reset()` is invoked.
3. In staging/production, `EMAIL_PROVIDER=dev_capture` is rejected by `Settings` validation. Neither provider logs raw tokens.
4. `POST /api/auth/reset-password` verifies the hashed token is unused and unexpired, marks `used_at`, updates the Argon2id password hash, revokes **all** active sessions, and logs `auth.password_reset_completed`.
