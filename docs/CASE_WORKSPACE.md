# Investigator Case Workspace (React)

The React investigator workspace (`frontend/src/pages/`) connects directly to the live CyberTrace AI FastAPI backend using React Router v7, TanStack Query v5, Tailwind CSS v4, and the centralized `AuthContext`.

## 1. Screens Implemented

- **Cases List** (`CasesPage.tsx`, route `/cases`):
  - Displays case reference, title, status badge, priority badge, and creation date.
  - Supports search, status filter, priority filter, and pagination.
  - Permission-aware **New Case** creation form (`cases.create`).
- **Case Details** (`CaseDetailPage.tsx`, route `/cases/:caseId`):
  - **Overview tab**: Description, tags, and valid-only lifecycle transitions (`NEXT_VALID_STATUSES`) with reason input and optimistic version display.
  - **Notes tab**: View preserved notes and add new notes (gated by `cases.notes.create`).
  - **Conversations tab**: Conversation list with Pause/Resume/Stop controls (gated by `conversations.pause`, `conversations.resume`, `conversations.stop`) and chronological message timeline displaying `external_message_id` and `sent_at`.
  - **Evidence tab**: Upload evidence (`evidence.create`), display SHA-256 digest and integrity status, trigger verification (`evidence.verify`), download authorized bytes, and inspect verification history.
  - **Activity tab**: Operational activity timeline from `case_activity`.
- **MFA Management** (`MfaPage.tsx`, route `/mfa`):
  - Displays live MFA status and remaining recovery code count.
  - Supports TOTP enrollment showing Base32 secret, `otpauth://` URI, and 8 single-use recovery codes **once**.
  - Clears enrollment secret and recovery codes from React state immediately after verification succeeds.
  - Supports disabling MFA with current password + valid TOTP code.

## 2. Security Boundary

Frontend permission checks (`hasPermission(...)`) improve usability only. The backend independently enforces RBAC permissions and case-level authorization on every request.
