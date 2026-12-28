# RBAC Permission Matrix

CyberTrace AI applies a **deny-by-default** server-side authorization model backed by PostgreSQL tables `roles`, `permissions`, `user_roles`, and `role_permissions`.

Privileged roles (`admin`) cannot be self-assigned and may only be granted/revoked by an existing `admin`. Task 01 aliases (`lead_investigator`, `auditor`, `viewer`) remain mapped for backward compatibility.

## Core Role Matrix

| Permission Key | Admin | Senior Investigator | Investigator | Reviewer | Read-only Analyst |
| --- | :---: | :---: | :---: | :---: | :---: |
| `auth.login`, `auth.logout`, `auth.manage_sessions` | Yes | Yes | Yes | Yes | Yes |
| `system.read` | Yes | Yes | Yes | Yes | Yes |
| `users.read` | Yes | Yes | — | — | — |
| `users.create` / `users.update` / `users.disable` / `users.manage_roles` | Yes | — | — | — | — |
| `cases.create` / `cases.assign` / `cases.close` | Yes | Yes | — | — | — |
| `cases.delete` | Yes | — | — | — | — |
| `cases.read` | Yes | Yes | Yes | Yes | Yes |
| `cases.update` | Yes | Yes | Yes | — | — |
| `conversations.read` | Yes | Yes | Yes | Yes | — |
| `conversations.manage` | Yes | Yes | Yes | — | — |
| `conversations.pause` / `conversations.stop` | Yes | Yes | Yes | Yes | — |
| `conversations.resume` | Yes | Yes | — | — | — |
| `indicators.read` / `relationships.read` / `profiles.read` | Yes | Yes | Yes | Yes | Yes |
| `indicators.manage` | Yes | Yes | Yes | — | — |
| `relationships.review` | Yes | Yes | — | Yes | — |
| `evidence.read` | Yes | Yes | Yes | Yes | Yes |
| `evidence.create` | Yes | Yes | Yes | — | — |
| `evidence.verify` | Yes | Yes | Yes | Yes | — |
| `evidence.export` | Yes | Yes | — | — | — |
| `reports.read` | Yes | Yes | Yes | Yes | Yes |
| `reports.generate` | Yes | Yes | Yes | — | — |
| `reports.export` | Yes | Yes | — | — | — |
| `system.audit.read` | Yes | Yes | — | — | — |
| `system.settings.read` / `system.settings.update` / `system.connectors.manage` | Yes | — | — | — | — |

## Case-Level Isolation

Role permissions alone do **not** grant access to arbitrary cases. `require_case_access()` (`backend/app/api/deps.py`) additionally requires that the caller is:
1. Explicitly assigned `admin` (administrative oversight policy), **OR**
2. The case creator (`cases.created_by == user.id`), **OR**
3. Listed in `case_members` with an acceptable `access_level` (`owner`, `editor`, `reviewer`, `read_only`).
