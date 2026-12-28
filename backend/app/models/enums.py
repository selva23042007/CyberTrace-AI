"""Domain enumerations and value sets shared across ORM models and schemas."""

from __future__ import annotations

from enum import StrEnum


class CasePriority(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class CaseSeverity(StrEnum):
    INFORMATIONAL = "informational"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class CaseStatus(StrEnum):
    DRAFT = "draft"
    OPEN = "open"
    UNDER_INVESTIGATION = "under_investigation"
    PENDING_REVIEW = "pending_review"
    ON_HOLD = "on_hold"
    CLOSED = "closed"
    ARCHIVED = "archived"
    # Backward-compatible aliases retained from Task 02
    AUTHORIZED = "authorized"
    ACTIVE = "active"
    PAUSED = "paused"
    UNDER_REVIEW = "under_review"


class CaseAccessLevel(StrEnum):
    OWNER = "owner"
    EDITOR = "editor"
    REVIEWER = "reviewer"
    READ_ONLY = "read_only"


class CaseMemberRole(StrEnum):
    CASE_OWNER = "case_owner"
    LEAD_INVESTIGATOR = "lead_investigator"
    INVESTIGATOR = "investigator"
    REVIEWER = "reviewer"
    OBSERVER = "observer"


class CaseNoteType(StrEnum):
    GENERAL = "general"
    INVESTIGATION_UPDATE = "investigation_update"
    OBSERVATION = "observation"
    HYPOTHESIS = "hypothesis"
    REVIEW_COMMENT = "review_comment"
    DECISION = "decision"


MEMBER_ROLE_TO_ACCESS_LEVEL: dict[CaseMemberRole, CaseAccessLevel] = {
    CaseMemberRole.CASE_OWNER: CaseAccessLevel.OWNER,
    CaseMemberRole.LEAD_INVESTIGATOR: CaseAccessLevel.EDITOR,
    CaseMemberRole.INVESTIGATOR: CaseAccessLevel.EDITOR,
    CaseMemberRole.REVIEWER: CaseAccessLevel.REVIEWER,
    CaseMemberRole.OBSERVER: CaseAccessLevel.READ_ONLY,
}


class ConnectionStatus(StrEnum):
    UNCONFIGURED = "unconfigured"
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    ERROR = "error"
    DISABLED = "disabled"


class ProcessingStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    PROCESSED = "processed"
    FAILED = "failed"
    IGNORED = "ignored"


class ConversationStatus(StrEnum):
    OPEN = "open"
    PAUSED = "paused"
    AWAITING_REVIEW = "awaiting_review"
    CLOSED = "closed"
    ARCHIVED = "archived"


class SenderType(StrEnum):
    EXTERNAL_PARTICIPANT = "external_participant"
    SANDBOX_AGENT = "sandbox_agent"
    INVESTIGATOR = "investigator"
    SYSTEM = "system"


class IndicatorType(StrEnum):
    NAME = "name"
    ALIAS = "alias"
    PHONE = "phone"
    EMAIL = "email"
    USERNAME = "username"
    UPI_ID = "upi_id"
    PAYMENT_ID = "payment_id"
    WALLET_ADDRESS = "wallet_address"
    WEBSITE = "website"
    DOMAIN = "domain"
    CLAIMED_LOCATION = "claimed_location"
    ASSOCIATED_ACCOUNT = "associated_account"
    OTHER = "other"


class IndicatorClassification(StrEnum):
    DIRECTLY_OBSERVED = "directly_observed"
    UNVERIFIED_CLAIM = "unverified_claim"
    AI_INFERENCE = "ai_inference"


class VerificationStatus(StrEnum):
    UNVERIFIED = "unverified"
    CORROBORATED = "corroborated"
    VERIFIED = "verified"
    DISPUTED = "disputed"
    REJECTED = "rejected"


class MatchType(StrEnum):
    EXACT = "exact"
    NORMALIZED_EXACT = "normalized_exact"
    POSSIBLE_SIMILARITY = "possible_similarity"
    CONTRADICTORY = "contradictory"


class ReviewStatus(StrEnum):
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    NEEDS_REVISION = "needs_revision"


class ExecutionStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class IntegrityStatus(StrEnum):
    RECORDED = "recorded"
    VERIFIED = "verified"
    MISMATCH = "mismatch"
    UNAVAILABLE = "unavailable"


class VerificationResult(StrEnum):
    MATCH = "match"
    MISMATCH = "mismatch"
    ERROR = "error"


class ApprovalStatus(StrEnum):
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class ControlStatus(StrEnum):
    PENDING_REVIEW = "pending_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    PAUSED = "paused"
    STOPPED = "stopped"


class ReportStatus(StrEnum):
    QUEUED = "queued"
    GENERATING = "generating"
    READY = "ready"
    FAILED = "failed"
    ARCHIVED = "archived"


def sql_in_values(enum_cls: type[StrEnum]) -> str:
    """Return SQL-quoted value list for CHECK constraints."""
    return ", ".join(f"'{member.value}'" for member in enum_cls)
