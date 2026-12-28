# CyberTrace AI — Case Management Module (`PROMPT 04`)

## 1. Architecture

Case Management extends CyberTrace AI's layered modular monolith:
- **Models:** [backend/app/models/case.py](file:///c:/Users/SELVA%20PERUMAL%20S/OneDrive/Desktop/honeypot/backend/app/models/case.py) (`Case`, `CaseReferenceCounter`, `CaseMember`, `CaseNote`, `CaseNoteRevision`, `CaseStatusHistory`, `CaseAssignmentHistory`, `CaseTag`, `CaseTagLink`, `CaseActivity`)
- **Repository:** [case_repository.py](file:///c:/Users/SELVA%20PERUMAL%20S/OneDrive/Desktop/honeypot/backend/app/repositories/case_repository.py)
- **Service & Lifecycle Engine:** [case_service.py](file:///c:/Users/SELVA%20PERUMAL%20S/OneDrive/Desktop/honeypot/backend/app/services/case_service.py)
- **Schemas:** [schemas/case.py](file:///c:/Users/SELVA%20PERUMAL%20S/OneDrive/Desktop/honeypot/backend/app/schemas/case.py)
- **REST Endpoints:** [endpoints/cases.py](file:///c:/Users/SELVA%20PERUMAL%20S/OneDrive/Desktop/honeypot/backend/app/api/v1/endpoints/cases.py) (mounted under both `/api/cases` and `/api/v1/cases`)
- **Frontend API Client:** [casesApi.ts](file:///c:/Users/SELVA%20PERUMAL%20S/OneDrive/Desktop/honeypot/frontend/src/features/cases/casesApi.ts) & [types/cases.ts](file:///c:/Users/SELVA%20PERUMAL%20S/OneDrive/Desktop/honeypot/frontend/src/types/cases.ts)

## 2. Case Lifecycle State Diagram

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> open
    open --> under_investigation
    open --> on_hold
    under_investigation --> pending_review
    under_investigation --> on_hold
    pending_review --> under_investigation
    pending_review --> closed
    on_hold --> open
    on_hold --> under_investigation
    closed --> under_investigation: Authorized reopen (reason required)
    closed --> archived
    archived --> [*]
```

- Invalid transitions return `HTTP 409`.
- `closed`, `on_hold`, and reopening require a non-empty `reason`.
- Optimistic concurrency (`version` column) rejects stale `PATCH`/lifecycle updates with `HTTP 409`.
- Clients cannot alter `status`, `created_by`, or `created_at` through `PATCH /api/cases/{case_id}` (`extra="forbid"`).

## 3. Concurrency-Safe Case Reference Generation

References follow `CYB-YYYY-XXXXXX` (e.g., `CYB-2026-000001`). Instead of counting existing rows, `CaseRepository.next_case_reference(year)` executes an atomic database upsert:

```sql
INSERT INTO case_reference_counters (year, last_sequence, updated_at)
VALUES (:year, 1, CURRENT_TIMESTAMP)
ON CONFLICT (year) DO UPDATE
SET last_sequence = case_reference_counters.last_sequence + 1,
    updated_at = CURRENT_TIMESTAMP
RETURNING last_sequence;
```

Backed by `UNIQUE (case_reference)` on `cases`.

## 4. API Endpoints

| Method | Path | Permission | Purpose |
| --- | --- | --- | --- |
| `POST` | `/api/cases/` | `cases.create` | Create case (auto-generates `CYB-YYYY-XXXXXX`) |
| `GET` | `/api/cases/` | `cases.view` | List accessible cases (filters, sort, pagination) |
| `GET` | `/api/cases/{case_id}` | `cases.view` + case access | Case detail + active members + tags + `available_actions` |
| `PATCH` | `/api/cases/{case_id}` | `cases.update` + case access | Update metadata (optimistic `version` required) |
| `DELETE` | `/api/cases/{case_id}` | `cases.view` + case access | Disabled (`409`); directs callers to `/archive` |
| `PUT` | `/api/cases/{case_id}/assign` | `cases.assign` + case access | Assign active primary investigator |
| `GET` | `/api/cases/{case_id}/assignments` \| `/assignment-history` | `cases.history.view` + case access | Assignment history |
| `GET` | `/api/cases/{case_id}/members` | `cases.view` + case access | List active members |
| `POST` | `/api/cases/{case_id}/members` | `cases.manage_members` + case access | Add member (partial unique active constraint) |
| `DELETE` | `/api/cases/{case_id}/members/{user_id}` | `cases.manage_members` + case access | Soft-remove member (`is_active=false`) |
| `POST` | `/api/cases/{case_id}/status` | `cases.change_status` + case access | Validate & transition lifecycle status |
| `POST` | `/api/cases/{case_id}/close` | `cases.close` + case access | Close case (`reason` required) |
| `POST` | `/api/cases/{case_id}/reopen` | `cases.reopen` + case access | Reopen closed case (`reason` required) |
| `POST` | `/api/cases/{case_id}/archive` | `cases.archive` + case access | Archive closed case |
| `GET` | `/api/cases/{case_id}/notes` | `cases.notes.view` + case access | Paginated notes |
| `POST` | `/api/cases/{case_id}/notes` | `cases.notes.create` + case access | Add note |
| `GET` | `/api/cases/{case_id}/notes/{note_id}` | `cases.notes.view` + case access | Single note (cross-case blocked) |
| `PATCH` | `/api/cases/{case_id}/notes/{note_id}` | `cases.notes.update` + case access | Edit note (saves `case_note_revisions` snapshot) |
| `GET` | `/api/cases/{case_id}/tags` | `cases.view` + case access | List case tags |
| `POST` | `/api/cases/{case_id}/tags` | `cases.tags.manage` + case access | Attach normalized tag |
| `DELETE` | `/api/cases/{case_id}/tags/{tag_id}` | `cases.tags.manage` + case access | Detach tag |
| `GET` | `/api/cases/{case_id}/activity` | `cases.activity.view` + case access | Operational activity timeline |
| `GET` | `/api/cases/{case_id}/status-history` | `cases.history.view` + case access | Lifecycle status history |

## 5. Authorization & Security Notes

- Every single-case route enforces `require_case_access`: caller must hold the endpoint's RBAC permission **AND** be an `admin` / `cases.view_all` holder, the creator, the assigned investigator, or an **active** `case_members` entry.
- Operational timeline (`case_activities`) is separated from security accountability (`audit_logs`).
- Standard PostgreSQL rows are **not** cryptographically tamper-proof; future hardening adds append-only triggers, hash chaining, and SIEM export.

## 6. Migrations & Tests

```powershell
# Apply migration 0004 (ensure DATABASE_URL is configured in .env; NEVER commit credentials)
cd backend
.\.venv\Scripts\python.exe -m alembic upgrade head

# Run tests & lint
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\ruff.exe check app tests migrations
```

## 7. Known Limitations

- Single-organization deployment (no `organization_id` tenant table yet).
- Local PostgreSQL server was not listening on `127.0.0.1:5432` during verification; live Postgres execution awaits starting PostgreSQL / Docker Desktop.
- React Case Workspace UI pages are scheduled for the next frontend milestone (typed API client `casesApi.ts` is ready).
