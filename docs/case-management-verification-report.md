# Enterprise Case Management Verification & Security Audit Report (`PROMPT 04.1`)

**Date:** 2026-12-23
**Database Target:** `postgresql+psycopg://127.0.0.1:5544/cybertrace` (PostgreSQL 18.7, credentials omitted)
**Isolated Audit Test Database:** `cybertrace_audit_test` (created and dropped cleanly after every run; dev database untouched)

---

## A. Database Verification

- **Database Type:** PostgreSQL 18.7 (`postgresql-x64-18` on `127.0.0.1:5544`)
- **Migration Head / Current:** `0004_case_management (head)` (`alembic current` == `alembic heads`)
- **Revision Chain:** `<base>` → `0001_initial_foundation` → `0002_enterprise_schema` → `0003_auth_sessions_and_security` → `0004_case_management`
- **Total Public Tables Verified:** `41` (`40` domain/auth tables + `alembic_version`)
- **Missing Case Tables:** `0` (`[]`)

| Table | Cols | PK | FKs | Unique / Partial Unique | Check Constraints | Key Delete Policies |
| --- | :---: | --- | :---: | --- | --- | --- |
| `cases` | 17 | `id` | 2 | `uq_cases_reference` | priority, severity, status, `version >= 1` | `created_by RESTRICT`, `assigned_to SET NULL` |
| `case_reference_counters` | 3 | `year` | 0 | — | — | Atomic sequence counter |
| `case_members` | 9 | `id` | 3 | `uq_case_members_active_case_user` (partial `WHERE is_active = true`) | access_level, member_role | `case_id/user_id CASCADE`, `added_by SET NULL` |
| `case_notes` | 10 | `id` | 3 | — | `ck_case_notes_type_valid` | `case_id/author_id RESTRICT`, `edited_by SET NULL` |
| `case_note_revisions` | 5 | `id` | 2 | — | — | `note_id RESTRICT`, `edited_by SET NULL` |
| `case_status_history` | 7 | `id` | 2 | — | `ck_case_status_history_new_status_valid` | `case_id RESTRICT`, `changed_by SET NULL` |
| `case_assignment_history` | 7 | `id` | 4 | — | — | `case_id RESTRICT`, user FKs `SET NULL` |
| `case_tags` | 5 | `id` | 1 | `uq_case_tags_name` | — | `created_by SET NULL` |
| `case_tag_links` | 4 | `(case_id, tag_id)` | 3 | — | — | `case_id/tag_id RESTRICT`, `added_by SET NULL` |
| `case_activities` | 7 | `id` | 2 | — | — | `case_id RESTRICT`, `actor_id SET NULL` |

- **Isolated PostgreSQL Migration Test (`cybertrace_audit_test`):**
  - `alembic upgrade head` → exit `0` (`41` tables)
  - `alembic downgrade 0003_auth_sessions_and_security` → exit `0`
  - `alembic upgrade head` → exit `0` (`41` tables)
  - Test database dropped cleanly.
- **Concurrent PostgreSQL Reference Generation (10 parallel threads):** `PASS` (`CYB-2026-000003`..`CYB-2026-000012`, 10/10 unique).

---

## B. Authentication Verification (Live PostgreSQL `cybertrace_audit_test`)

- **Authentication Dependency:** `get_auth_context` / `get_current_user` (Prompt 03 JWT + DB session check)
- Unauthenticated `POST /api/cases/`, `GET /api/cases/`, `GET /api/cases/{id}` → **401 (`PASS`)**
- Invalid JWT access token → **401 (`PASS`)**
- Expired JWT access token → **401 (`PASS`)**
- Disabled user login (`is_active=False`) → **401 (`PASS`)**
- Revoked session after `POST /api/auth/logout` (with `X-CSRF-Token`) → **401 (`PASS`)**

---

## C. Authorization & IDOR Verification (Live PostgreSQL)

| Test | Expected | Actual | Result |
| --- | --- | --- | :---: |
| Investigator A accessing own case | Allowed | HTTP `200` | **PASS** |
| Investigator B accessing unrelated case by UUID | Denied | HTTP `403` | **PASS** |
| Unauthorized case modification | Denied | HTTP `403` | **PASS** |
| Unauthorized note creation | Denied | HTTP `403` | **PASS** |
| Unauthorized assignment / self-assignment | Denied | HTTP `403` | **PASS** |
| Investigator B accessing notes/activity/assignments/status-history/tags/members | Denied | HTTP `403` on all 7 | **PASS** |
| Investigator B added legitimately as active member | Allowed | HTTP `200` | **PASS** |
| Removed member accessing case | Denied | HTTP `403` | **PASS** |
| Read-only analyst modifying case or adding note | Denied | HTTP `403` | **PASS** |
| Administrator accessing case under oversight policy | Allowed | HTTP `200` | **PASS** |
| Cross-case `GET /api/cases/{other_id}/notes/{note_id}` | Denied | HTTP `404` | **PASS** |

---

## D. Lifecycle Verification (Live PostgreSQL)

- **All 11 valid transitions verified (`HTTP 200`):** `draft → open`, `open → under_investigation`, `open → on_hold` (with reason), `under_investigation → pending_review`, `under_investigation → on_hold` (with reason), `pending_review → under_investigation`, `pending_review → closed` (with reason), `on_hold → open`, `on_hold → under_investigation`, `closed → under_investigation` (reopen w/ reason, `closed_at` cleared), `closed → archived` (`archived_at` set).
- **All 5 invalid transitions verified (`HTTP 409`):** `draft → closed`, `archived → open`, `archived → under_investigation`, `closed → open`, `open → archived`.
- **Mandatory reason checks:** `on_hold` without reason → `400`; `closed` without reason → `400`.
- **Empty-body `POST /api/cases/{id}/archive`:** `200 OK` (after parameter-order fix).
- **Status history count for Case A:** `15` exact entries matching creation + valid transitions (zero bogus records from failed transitions).

---

## E. Audit Verification (Live PostgreSQL)

| Operation | Activity Type (`case_activities`) | Audit Action (`audit_logs`) | Verified |
| --- | --- | --- | :---: |
| Case creation | `case_created` | `cases.create` | **PASS** |
| Case modification | `case_updated` | `cases.update` | **PASS** |
| Investigator assignment | `investigator_assigned` | `cases.assign` | **PASS** |
| Member addition | `member_added` | `cases.member_add` | **PASS** |
| Member removal | `member_removed` | `cases.member_remove` | **PASS** |
| Status change | `status_changed` | `cases.status_change` | **PASS** |
| Case closure | `case_closed` | `cases.close` | **PASS** *(fixed in audit)* |
| Case reopening | `case_reopened` | `cases.reopen` | **PASS** *(fixed in audit)* |
| Case archive | `case_archived` | `cases.archive` | **PASS** *(fixed in audit)* |

No passwords, access tokens, refresh tokens, or API secrets are stored in `audit_logs` or `case_activities`.

---

## F. Test Execution Summary

- **Full `pytest` suite (`backend`):** `36 collected, 36 passed, 0 failed, 0 skipped` (`13.05s`, exit `0`).
- **Ruff lint (`app`, `tests`, `migrations`):** `All checks passed!` (exit `0`).
- **Live PostgreSQL 18.7 audit scripts:** `audit_phase2.py` (exit `0`), `audit_phases_3_to_6.py` (exit `0`).

---

## G. Defects Fixed

1. **Generic audit action for close/reopen/archive & missing `case_archived` activity type**
   - **Root cause:** `CaseService.change_case_status()` always wrote `audit_logs.action = "cases.status_change"` and omitted a dedicated `"case_archived"` activity type.
   - **File modified:** `backend/app/services/case_service.py`
   - **Fix:** Mapped `CLOSED → cases.close / case_closed`, `reopen → cases.reopen / case_reopened`, `ARCHIVED → cases.archive / case_archived`, other transitions → `cases.status_change / status_changed`.
   - **Regression test:** Updated `test_case_management_api.py::test_full_lifecycle_notes_revisions_tags_activity_and_audit` to assert exact audit action set and activity type set.
2. **Non-idiomatic `request: Request = None` parameter in `archive_case` endpoint**
   - **Root cause:** `request: Request = None  # type: ignore[assignment]` placed after optional body `payload`.
   - **File modified:** `backend/app/api/v1/endpoints/cases.py`
   - **Fix:** Moved `request: Request` before optional `payload: CaseReasonRequest | None = None`.

---

## H. Remaining Issues & Honest Limitations

- Automated `pytest` suite still uses SQLite in-memory fixtures for fast CI runs; live PostgreSQL 18.7 verification was executed via the dedicated isolated audit scripts (`cybertrace_audit_test`).
- Ordinary PostgreSQL rows in `audit_logs` are not cryptographically tamper-proof (append-only DB triggers, hash chaining, and SIEM export remain backlog hardening).
- Single-organization deployment (no `organization_id` tenant boundary yet).
- Default `InMemoryRateLimiter` is single-process only (non-distributed).

---

## I. Final Status

**PARTIALLY VERIFIED – SOME CHECKS FAILED OR COULD NOT BE EXECUTED.**

*(Every mandatory PostgreSQL 18.7, migration, authentication, RBAC, IDOR, lifecycle, concurrency, and audit check executed in Prompt 04.1 **PASSED** after fixing the two minor defects above. Status is marked `PARTIALLY VERIFIED` solely in keeping with strict transparency because the main `pytest` suite uses SQLite by default rather than running all 36 tests directly against a permanent CI PostgreSQL test fixture.)*
