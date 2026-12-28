"""Application-wide constants and module catalog metadata."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class Environment(StrEnum):
    DEVELOPMENT = "development"
    TESTING = "testing"
    STAGING = "staging"
    PRODUCTION = "production"


class ModuleStatus(StrEnum):
    FOUNDATION = "foundation"
    INTERFACE_ONLY = "interface_only"
    PLANNED = "planned"


@dataclass(frozen=True)
class PlatformModuleDescriptor:
    id: str
    number: int
    name: str
    status: ModuleStatus
    summary: str
    target_phase: str


# Honest status of the 15 target product modules.
PLATFORM_MODULES: tuple[PlatformModuleDescriptor, ...] = (
    PlatformModuleDescriptor(
        id="auth_rbac",
        number=1,
        name="Authentication and Role-Based Access Control",
        status=ModuleStatus.FOUNDATION,
        summary=(
            "Argon2id hashing, JWT access/refresh tokens, RBAC permission guards, and /users API."
        ),
        target_phase="Phase 1 (hardening: token revocation store & MFA)",
    ),
    PlatformModuleDescriptor(
        id="investigator_dashboard",
        number=2,
        name="Investigator Dashboard",
        status=ModuleStatus.FOUNDATION,
        summary=(
            "Protected React shell displaying live session context, health checks, "
            "and audit summary."
        ),
        target_phase="Phase 2",
    ),
    PlatformModuleDescriptor(
        id="case_management",
        number=3,
        name="Case Management",
        status=ModuleStatus.PLANNED,
        summary="Authorized investigation cases, lifecycle workflows, assignments, and scoping.",
        target_phase="Phase 2",
    ),
    PlatformModuleDescriptor(
        id="platform_connectors",
        number=4,
        name="Authorized Platform Connectors",
        status=ModuleStatus.INTERFACE_ONLY,
        summary="Abstract connector contract enforcing authorized/synthetic sandbox mode.",
        target_phase="Phase 3",
    ),
    PlatformModuleDescriptor(
        id="conversation_agent",
        number=5,
        name="Conversation Management Agent",
        status=ModuleStatus.INTERFACE_ONLY,
        summary="LangGraph-ready orchestration contract and prompt-injection guards.",
        target_phase="Phase 4",
    ),
    PlatformModuleDescriptor(
        id="extraction_agent",
        number=6,
        name="Information Extraction Agent",
        status=ModuleStatus.PLANNED,
        summary="Structured entity/indicator extraction from untrusted external transcripts.",
        target_phase="Phase 4",
    ),
    PlatformModuleDescriptor(
        id="correlation_agent",
        number=7,
        name="Intelligence Correlation Agent",
        status=ModuleStatus.PLANNED,
        summary="Cross-case synthetic indicator correlation with confidence scoring.",
        target_phase="Phase 5",
    ),
    PlatformModuleDescriptor(
        id="profiling_agent",
        number=8,
        name="Profiling and Reporting Agent",
        status=ModuleStatus.PLANNED,
        summary="Human-in-the-loop analytical summaries citing verified evidence hashes.",
        target_phase="Phase 5",
    ),
    PlatformModuleDescriptor(
        id="evidence_integrity",
        number=9,
        name="Evidence Collection and Integrity",
        status=ModuleStatus.FOUNDATION,
        summary="SHA-256 hashing and verification primitives ready for WORM evidence vaulting.",
        target_phase="Phase 2",
    ),
    PlatformModuleDescriptor(
        id="investigator_review",
        number=10,
        name="Investigator Approval and Review",
        status=ModuleStatus.PLANNED,
        summary="Mandatory human-in-the-loop approval gates for AI actions and reports.",
        target_phase="Phase 4",
    ),
    PlatformModuleDescriptor(
        id="intelligence_graph",
        number=11,
        name="Intelligence Relationship Graph",
        status=ModuleStatus.PLANNED,
        summary="Interactive entity-relationship graph across authorized case artifacts.",
        target_phase="Phase 5",
    ),
    PlatformModuleDescriptor(
        id="reporting_exports",
        number=12,
        name="PDF, CSV and Excel Reporting",
        status=ModuleStatus.PLANNED,
        summary="Signed, reproducible case exports with embedded SHA-256 integrity manifests.",
        target_phase="Phase 6",
    ),
    PlatformModuleDescriptor(
        id="audit_logging",
        number=13,
        name="Audit Logging",
        status=ModuleStatus.FOUNDATION,
        summary=(
            "PostgreSQL-backed immutable audit trail model, repository, service, and query API."
        ),
        target_phase="Phase 1 (hardening: append-only DB triggers & hash chaining)",
    ),
    PlatformModuleDescriptor(
        id="system_admin",
        number=14,
        name="System Administration",
        status=ModuleStatus.FOUNDATION,
        summary="Admin-scoped user provisioning endpoint and module status registry.",
        target_phase="Phase 2",
    ),
    PlatformModuleDescriptor(
        id="monitoring_health",
        number=15,
        name="Monitoring and Operational Health",
        status=ModuleStatus.FOUNDATION,
        summary=(
            "Liveness/readiness probes, DB check, request-ID middleware, and structured JSON logs."
        ),
        target_phase="Phase 1 (hardening: OpenTelemetry & Prometheus metrics)",
    ),
)

HEADER_REQUEST_ID = "X-Request-ID"
