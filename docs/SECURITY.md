# Security & Compliance Baseline

## 1. Authorized-Use Policy

CyberTrace AI is engineered strictly for **authorized, controlled environments using synthetic information and consenting test participants**. The following are explicitly prohibited in code, configuration, and operations:

- Unauthorized access to third-party accounts or services.
- Collection, storage, or solicitation of real credentials, session cookies, or OTPs.
- CAPTCHA solving or bypass, anti-bot evasion, or platform-restriction circumvention.
- Unsolicited engagement with real suspects or members of the public.

## 2. Implemented Controls (Task 01)

| Control | Implementation | Location |
| --- | --- | --- |
| Password hashing | Argon2id (`time_cost=2`, `memory_cost=65536 KiB`, `parallelism=1`) with automatic rehash check | `backend/app/security/password.py` |
| Authentication | Signed JWT access (15 min) & refresh (7 day) tokens validating `alg`, `iss`, `aud`, `exp`, `nbf`, `jti`, `type` | `backend/app/security/jwt.py` |
| Authorization (RBAC) | Server-side permission resolution across 6 roles (`admin`, `lead_investigator`, `investigator`, `analyst`, `auditor`, `viewer`) | `backend/app/security/rbac.py`, `backend/app/api/deps.py` |
| Secrets management | Env-only config via Pydantic Settings; `.env` gitignored; production rejects placeholder JWT secrets & SQLite | `backend/app/core/config.py`, `.env.example` |
| CORS & Host protection | Strict origin allowlist (wildcards rejected); `TrustedHostMiddleware` | `backend/app/main.py` |
| Security headers | `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Cache-Control: no-store`, CSP on Nginx | `backend/app/main.py`, `frontend/nginx.conf` |
| Safe error handling | Centralized exception handlers returning structured envelopes; stack traces never sent to clients | `backend/app/core/exceptions.py` |
| SQL injection defense | SQLAlchemy 2.x parameterized ORM queries exclusively | `backend/app/repositories/` |
| Prompt injection defense-in-depth | NFKC normalization, control-char stripping, delimiter escaping, random data envelopes, risk flagging, system isolation policy | `backend/app/security/untrusted.py`, `backend/app/agents/guards/prompt_builder.py` |
| Evidence integrity | SHA-256 bytes/streaming-file/canonical-JSON hashing + constant-time verification (`hmac.compare_digest`) | `backend/app/security/hashing.py` |
| Audit logging | Append-only PostgreSQL `audit_logs` table recording actor, action, outcome, IP, User-Agent, and `request_id` | `backend/app/models/audit_log.py`, `backend/app/services/audit_service.py` |
| Secret redaction in logs | Automatic masking of sensitive keys in structured JSON logs | `backend/app/core/logging.py` |
| Container hardening | Non-root users, read-only root filesystems, `no-new-privileges:true`, localhost-bound host ports | `docker-compose.yml`, `backend/Dockerfile`, `frontend/Dockerfile` |
| Frontend token handling | Access tokens held in memory only (never `localStorage`) | `frontend/src/features/auth/AuthContext.tsx` |

## 3. Known Security Hardening Backlog (Scheduled Next)

These items are **not yet complete** and are tracked honestly in the roadmap:

1. Server-side JWT revocation / refresh-token rotation tracking (`jti` denylist or DB/Redis session table).
2. Migrate browser refresh token transport to `HttpOnly; Secure; SameSite=Strict` cookies with CSRF protection.
3. Rate limiting & account lockout protection on `/api/v1/auth/login` and `/api/v1/auth/refresh`.
4. Multi-factor authentication (TOTP / WebAuthn) for investigator and admin roles.
5. PostgreSQL append-only triggers + SHA-256 hash chaining on `audit_logs` for tamper evidence.
6. Automated SAST/SCA CI pipeline (`ruff`, `pip-audit`, `npm audit`, Trivy container scans, secret scanning).
7. Cloud KMS + S3 Object Lock (WORM) evidence vault integration.

## 4. Untrusted Content Doctrine

Heuristic regex flags inside `sanitize_untrusted_text()` are **auditing aids only**, not a complete defense against prompt injection. The primary defense is architectural:
1. Untrusted text is structurally isolated from system instructions.
2. AI agents run with strict Pydantic schema validation and zero direct database/network write powers.
3. Consequential actions require explicit investigator approval before execution.
