"""SQLAlchemy ORM models exported for Alembic metadata discovery (31 tables)."""

from app.models.ai_agent import AgentRun, AIDecision
from app.models.audit_log import AuditLog
from app.models.auth import (
    AuthenticationSession,
    LoginAttempt,
    MFARecoveryCode,
    PasswordResetToken,
    UserMFA,
)
from app.models.case import (
    Case,
    CaseActivity,
    CaseAssignmentHistory,
    CaseMember,
    CaseNote,
    CaseNoteRevision,
    CaseReferenceCounter,
    CaseStatusHistory,
    CaseTag,
    CaseTagLink,
)
from app.models.connector import ConnectedAccount, ConnectorEvent, Platform
from app.models.control import Approval, EngagementControl
from app.models.conversation import Conversation, ConversationEvent, Message
from app.models.evidence import Evidence, EvidenceVerification
from app.models.intelligence import (
    CorrelationRun,
    Indicator,
    IndicatorSource,
    IndicatorTag,
    Profile,
    ProfileIndicator,
    Relationship,
)
from app.models.reporting import Notification, Report
from app.models.storage_object import StorageObject
from app.models.user import (
    PermissionRecord,
    Role,
    RolePermission,
    User,
    UserRole,
    user_roles,
)
from app.models.website import WebsiteExtraction, WebsiteInteractionEvent, WebsiteSession

__all__ = [
    "AIDecision",
    "AgentRun",
    "Approval",
    "AuditLog",
    "AuthenticationSession",
    "Case",
    "CaseActivity",
    "CaseAssignmentHistory",
    "CaseMember",
    "CaseNote",
    "CaseNoteRevision",
    "CaseReferenceCounter",
    "CaseStatusHistory",
    "CaseTag",
    "CaseTagLink",
    "ConnectedAccount",
    "ConnectorEvent",
    "Conversation",
    "ConversationEvent",
    "CorrelationRun",
    "EngagementControl",
    "Evidence",
    "EvidenceVerification",
    "Indicator",
    "IndicatorSource",
    "IndicatorTag",
    "LoginAttempt",
    "MFARecoveryCode",
    "Message",
    "Notification",
    "PasswordResetToken",
    "PermissionRecord",
    "Platform",
    "Profile",
    "ProfileIndicator",
    "Relationship",
    "Report",
    "Role",
    "RolePermission",
    "StorageObject",
    "User",
    "UserMFA",
    "UserRole",
    "WebsiteExtraction",
    "WebsiteInteractionEvent",
    "WebsiteSession",
    "user_roles",
]
