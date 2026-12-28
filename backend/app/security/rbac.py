"""Role-Based Access Control (RBAC) granular permission catalog and matrix."""

from __future__ import annotations

from collections.abc import Iterable
from enum import StrEnum


class Permission(StrEnum):
    # Authentication
    AUTH_LOGIN = "auth.login"
    AUTH_LOGOUT = "auth.logout"
    AUTH_MANAGE_SESSIONS = "auth.manage_sessions"

    # Users & RBAC
    USERS_READ = "users.read"
    USERS_CREATE = "users.create"
    USERS_UPDATE = "users.update"
    USERS_DISABLE = "users.disable"
    USERS_MANAGE_ROLES = "users.manage_roles"

    # Cases
    CASES_CREATE = "cases.create"
    CASES_READ = "cases.read"
    CASES_VIEW = "cases.view"
    CASES_VIEW_ALL = "cases.view_all"
    CASES_UPDATE = "cases.update"
    CASES_ASSIGN = "cases.assign"
    CASES_MANAGE_MEMBERS = "cases.manage_members"
    CASES_CHANGE_STATUS = "cases.change_status"
    CASES_CLOSE = "cases.close"
    CASES_REOPEN = "cases.reopen"
    CASES_ARCHIVE = "cases.archive"
    CASES_DELETE = "cases.delete"
    CASES_NOTES_CREATE = "cases.notes.create"
    CASES_NOTES_UPDATE = "cases.notes.update"
    CASES_NOTES_VIEW = "cases.notes.view"
    CASES_TAGS_MANAGE = "cases.tags.manage"
    CASES_ACTIVITY_VIEW = "cases.activity.view"
    CASES_HISTORY_VIEW = "cases.history.view"

    # Conversations
    CONVERSATIONS_READ = "conversations.read"
    CONVERSATIONS_MANAGE = "conversations.manage"
    CONVERSATIONS_PAUSE = "conversations.pause"
    CONVERSATIONS_RESUME = "conversations.resume"
    CONVERSATIONS_STOP = "conversations.stop"

    # Intelligence
    INDICATORS_READ = "indicators.read"
    INDICATORS_MANAGE = "indicators.manage"
    RELATIONSHIPS_READ = "relationships.read"
    RELATIONSHIPS_REVIEW = "relationships.review"
    PROFILES_READ = "profiles.read"

    # Evidence
    EVIDENCE_READ = "evidence.read"
    EVIDENCE_CREATE = "evidence.create"
    EVIDENCE_VERIFY = "evidence.verify"
    EVIDENCE_EXPORT = "evidence.export"

    # Reports
    REPORTS_READ = "reports.read"
    REPORTS_GENERATE = "reports.generate"
    REPORTS_EXPORT = "reports.export"

    # System
    SYSTEM_READ = "system.read"
    SYSTEM_SETTINGS_READ = "system.settings.read"
    SYSTEM_SETTINGS_UPDATE = "system.settings.update"
    SYSTEM_AUDIT_READ = "system.audit.read"
    SYSTEM_CONNECTORS_MANAGE = "system.connectors.manage"


PERMISSION_DESCRIPTIONS: dict[Permission, str] = {
    Permission.AUTH_LOGIN: "Authenticate into the platform.",
    Permission.AUTH_LOGOUT: "Sign out and revoke current session.",
    Permission.AUTH_MANAGE_SESSIONS: "List and revoke own authentication sessions.",
    Permission.USERS_READ: "View user accounts and role assignments.",
    Permission.USERS_CREATE: "Create new operator accounts.",
    Permission.USERS_UPDATE: "Update operator profile fields.",
    Permission.USERS_DISABLE: "Activate or deactivate operator accounts.",
    Permission.USERS_MANAGE_ROLES: "Assign or remove roles on operator accounts.",
    Permission.CASES_CREATE: "Create new authorized investigation cases.",
    Permission.CASES_READ: "Read authorized or assigned cases.",
    Permission.CASES_VIEW: "View individual authorized cases.",
    Permission.CASES_VIEW_ALL: "View all cases within authorized scope.",
    Permission.CASES_UPDATE: "Update authorized case metadata and notes.",
    Permission.CASES_ASSIGN: "Assign or reassign primary investigators.",
    Permission.CASES_MANAGE_MEMBERS: "Add or remove case team members.",
    Permission.CASES_CHANGE_STATUS: "Transition case lifecycle status.",
    Permission.CASES_CLOSE: "Close reviewed investigation cases.",
    Permission.CASES_REOPEN: "Reopen closed investigation cases.",
    Permission.CASES_ARCHIVE: "Archive closed investigation cases.",
    Permission.CASES_DELETE: "Administratively remove draft/unused cases.",
    Permission.CASES_NOTES_CREATE: "Add investigation or review notes to cases.",
    Permission.CASES_NOTES_UPDATE: "Edit permitted investigation notes.",
    Permission.CASES_NOTES_VIEW: "View case investigation notes.",
    Permission.CASES_TAGS_MANAGE: "Attach or detach tags on cases.",
    Permission.CASES_ACTIVITY_VIEW: "View operational case activity timeline.",
    Permission.CASES_HISTORY_VIEW: "View status and assignment history.",
    Permission.CONVERSATIONS_READ: "View authorized sandbox conversations and messages.",
    Permission.CONVERSATIONS_MANAGE: "Manage sandbox conversation workflows.",
    Permission.CONVERSATIONS_PAUSE: "Pause active conversation engagement.",
    Permission.CONVERSATIONS_RESUME: "Resume paused conversation engagement.",
    Permission.CONVERSATIONS_STOP: "Stop conversation engagement immediately.",
    Permission.INDICATORS_READ: "View extracted indicators and source excerpts.",
    Permission.INDICATORS_MANAGE: "Create, classify, and tag indicators.",
    Permission.RELATIONSHIPS_READ: "View intra-case indicator relationships.",
    Permission.RELATIONSHIPS_REVIEW: "Approve or reject proposed relationships.",
    Permission.PROFILES_READ: "View investigation lead profiles.",
    Permission.EVIDENCE_READ: "View evidence records and integrity history.",
    Permission.EVIDENCE_CREATE: "Register new evidence records.",
    Permission.EVIDENCE_VERIFY: "Execute SHA-256 evidence integrity verifications.",
    Permission.EVIDENCE_EXPORT: "Export authorized evidence manifests.",
    Permission.REPORTS_READ: "View generated case reports.",
    Permission.REPORTS_GENERATE: "Trigger report generation.",
    Permission.REPORTS_EXPORT: "Export generated reports.",
    Permission.SYSTEM_READ: "View module catalog and operational status.",
    Permission.SYSTEM_SETTINGS_READ: "Read platform configuration metadata.",
    Permission.SYSTEM_SETTINGS_UPDATE: "Update platform configuration.",
    Permission.SYSTEM_AUDIT_READ: "Read immutable security audit logs.",
    Permission.SYSTEM_CONNECTORS_MANAGE: "Configure authorized sandbox connectors.",
}

DEFAULT_ROLE_DEFINITIONS: dict[str, str] = {
    "admin": "Administrator: user/role administration, system configuration, and audit oversight.",
    "senior_investigator": (
        "Senior Investigator: leads authorized cases, assigns investigators, reviews links."
    ),
    "lead_investigator": "Alias for Senior Investigator (Task 01 backward compatibility).",
    "investigator": (
        "Investigator: accesses assigned cases, manages permitted records, generates reports."
    ),
    "reviewer": "Reviewer: reviews submitted associations, approvals, and permitted evidence.",
    "analyst": "Read-only Analyst: reads authorized cases, indicators, and reports.",
    "auditor": "Auditor: read-only access to audit trails, users, roles, and compliance status.",
    "viewer": "Viewer: minimal read-only access to system status and assigned summaries.",
}

PRIVILEGED_ROLES: frozenset[str] = frozenset({"admin"})

_COMMON_AUTH = frozenset(
    {
        Permission.AUTH_LOGIN,
        Permission.AUTH_LOGOUT,
        Permission.AUTH_MANAGE_SESSIONS,
        Permission.SYSTEM_READ,
    }
)

_SENIOR_INVESTIGATOR_PERMS = _COMMON_AUTH | frozenset(
    {
        Permission.USERS_READ,
        Permission.CASES_CREATE,
        Permission.CASES_READ,
        Permission.CASES_VIEW,
        Permission.CASES_VIEW_ALL,
        Permission.CASES_UPDATE,
        Permission.CASES_ASSIGN,
        Permission.CASES_MANAGE_MEMBERS,
        Permission.CASES_CHANGE_STATUS,
        Permission.CASES_CLOSE,
        Permission.CASES_REOPEN,
        Permission.CASES_ARCHIVE,
        Permission.CASES_NOTES_CREATE,
        Permission.CASES_NOTES_UPDATE,
        Permission.CASES_NOTES_VIEW,
        Permission.CASES_TAGS_MANAGE,
        Permission.CASES_ACTIVITY_VIEW,
        Permission.CASES_HISTORY_VIEW,
        Permission.CONVERSATIONS_READ,
        Permission.CONVERSATIONS_MANAGE,
        Permission.CONVERSATIONS_PAUSE,
        Permission.CONVERSATIONS_RESUME,
        Permission.CONVERSATIONS_STOP,
        Permission.INDICATORS_READ,
        Permission.INDICATORS_MANAGE,
        Permission.RELATIONSHIPS_READ,
        Permission.RELATIONSHIPS_REVIEW,
        Permission.PROFILES_READ,
        Permission.EVIDENCE_READ,
        Permission.EVIDENCE_CREATE,
        Permission.EVIDENCE_VERIFY,
        Permission.EVIDENCE_EXPORT,
        Permission.REPORTS_READ,
        Permission.REPORTS_GENERATE,
        Permission.REPORTS_EXPORT,
        Permission.SYSTEM_AUDIT_READ,
    }
)

ROLE_PERMISSIONS: dict[str, frozenset[Permission]] = {
    "admin": frozenset(Permission),
    "senior_investigator": _SENIOR_INVESTIGATOR_PERMS,
    "lead_investigator": _SENIOR_INVESTIGATOR_PERMS,
    "investigator": _COMMON_AUTH
    | frozenset(
        {
            Permission.CASES_CREATE,
            Permission.CASES_READ,
            Permission.CASES_VIEW,
            Permission.CASES_UPDATE,
            Permission.CASES_CHANGE_STATUS,
            Permission.CASES_NOTES_CREATE,
            Permission.CASES_NOTES_UPDATE,
            Permission.CASES_NOTES_VIEW,
            Permission.CASES_TAGS_MANAGE,
            Permission.CASES_ACTIVITY_VIEW,
            Permission.CASES_HISTORY_VIEW,
            Permission.CONVERSATIONS_READ,
            Permission.CONVERSATIONS_MANAGE,
            Permission.CONVERSATIONS_PAUSE,
            Permission.CONVERSATIONS_STOP,
            Permission.INDICATORS_READ,
            Permission.INDICATORS_MANAGE,
            Permission.RELATIONSHIPS_READ,
            Permission.PROFILES_READ,
            Permission.EVIDENCE_READ,
            Permission.EVIDENCE_CREATE,
            Permission.EVIDENCE_VERIFY,
            Permission.REPORTS_READ,
            Permission.REPORTS_GENERATE,
        }
    ),
    "reviewer": _COMMON_AUTH
    | frozenset(
        {
            Permission.CASES_READ,
            Permission.CASES_VIEW,
            Permission.CASES_CHANGE_STATUS,
            Permission.CASES_CLOSE,
            Permission.CASES_NOTES_CREATE,
            Permission.CASES_NOTES_VIEW,
            Permission.CASES_ACTIVITY_VIEW,
            Permission.CASES_HISTORY_VIEW,
            Permission.CONVERSATIONS_READ,
            Permission.CONVERSATIONS_PAUSE,
            Permission.CONVERSATIONS_STOP,
            Permission.INDICATORS_READ,
            Permission.RELATIONSHIPS_READ,
            Permission.RELATIONSHIPS_REVIEW,
            Permission.PROFILES_READ,
            Permission.EVIDENCE_READ,
            Permission.EVIDENCE_VERIFY,
            Permission.REPORTS_READ,
        }
    ),
    "analyst": _COMMON_AUTH
    | frozenset(
        {
            Permission.CASES_READ,
            Permission.CASES_VIEW,
            Permission.CASES_NOTES_VIEW,
            Permission.CASES_ACTIVITY_VIEW,
            Permission.CASES_HISTORY_VIEW,
            Permission.INDICATORS_READ,
            Permission.RELATIONSHIPS_READ,
            Permission.PROFILES_READ,
            Permission.EVIDENCE_READ,
            Permission.REPORTS_READ,
        }
    ),
    "auditor": _COMMON_AUTH
    | frozenset(
        {
            Permission.USERS_READ,
            Permission.CASES_READ,
            Permission.EVIDENCE_READ,
            Permission.REPORTS_READ,
            Permission.SYSTEM_AUDIT_READ,
            Permission.SYSTEM_SETTINGS_READ,
        }
    ),
    "viewer": _COMMON_AUTH | frozenset({Permission.CASES_READ}),
}


def resolve_permissions(role_names: Iterable[str]) -> set[Permission]:
    """Resolve union of permissions granted by a user's assigned roles (deny-by-default)."""
    resolved: set[Permission] = set()
    for name in role_names:
        resolved.update(ROLE_PERMISSIONS.get(name, frozenset()))
    return resolved


def has_all_permissions(role_names: Iterable[str], required: Iterable[Permission]) -> bool:
    """Return True if the role set grants every required permission."""
    granted = resolve_permissions(role_names)
    return set(required).issubset(granted)
