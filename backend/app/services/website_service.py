"""Website session lifecycle, adaptive extraction, Evidence Vault & AI integration."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.case import Case
from app.models.evidence import Evidence
from app.models.website import WebsiteExtraction, WebsiteInteractionEvent, WebsiteSession
from app.security.ssrf import validate_navigation_url
from app.security.untrusted import sanitize_untrusted_text
from app.services.audit_service import AuditService
from app.services.evidence_service import EvidenceService
from app.websites.registry import get_website_adapter_registry

ALLOWED_SESSION_TRANSITIONS: dict[str, frozenset[str]] = {
    "created": frozenset({"running", "stopped"}),
    "running": frozenset({"paused", "completed", "failed", "stopped"}),
    "paused": frozenset({"running", "stopped"}),
    "completed": frozenset(),
    "failed": frozenset({"stopped"}),
    "stopped": frozenset(),
}

_REPO_ROOT = Path(__file__).resolve().parents[3]
_SITE_FIXTURES: dict[str, Path] = {
    "ecommerce_a": _REPO_ROOT / "test-sites" / "site_a" / "index.html",
    "ecommerce_b": _REPO_ROOT / "test-sites" / "site_b" / "index.html",
}


class WebsiteIntelligenceService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._audit = AuditService(db)
        self._evidence = EvidenceService(db)

    def create_session(
        self,
        *,
        case_id: uuid.UUID,
        adapter_id: str,
        target_url: str,
        purpose: str,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> WebsiteSession:
        if self._db.get(Case, case_id) is None:
            raise NotFoundError("Case not found.")
        adapter = get_website_adapter_registry().get(adapter_id)
        if adapter is None:
            raise NotFoundError(f"Website adapter '{adapter_id}' not found.")

        safe_url = validate_navigation_url(target_url, approved_domains={adapter.target_domain})
        domain = (urlparse(safe_url).hostname or adapter.target_domain).lower()

        session = WebsiteSession(
            case_id=case_id,
            created_by=actor_id,
            adapter_id=adapter_id,
            approved_domain=domain,
            target_url=safe_url,
            purpose=purpose.strip(),
            status="created",
            session_config={"max_navigations": 10, "timeout_ms": 15_000},
        )
        self._db.add(session)
        self._db.flush()
        self._db.add(
            WebsiteInteractionEvent(
                session_id=session.id,
                event_type="session.created",
                page_url=safe_url,
                detail=f"Authorized website session created for {adapter.target_domain}.",
            )
        )
        self._audit.record(
            action="website.session.create",
            actor_user_id=actor_id,
            case_id=case_id,
            resource_type="website_session",
            resource_id=str(session.id),
            ip_address=ip_address,
            metadata={"adapter_id": adapter_id, "approved_domain": domain},
        )
        self._db.commit()
        self._db.refresh(session)
        return session

    def get_session(self, session_id: uuid.UUID) -> WebsiteSession:
        ws = self._db.get(WebsiteSession, session_id)
        if ws is None:
            raise NotFoundError("Website session not found.")
        return ws

    def list_sessions_by_case(
        self, *, case_id: uuid.UUID, page: int = 1, page_size: int = 20
    ) -> tuple[list[WebsiteSession], int]:
        total = (
            self._db.scalar(
                select(func.count(WebsiteSession.id)).where(WebsiteSession.case_id == case_id)
            )
            or 0
        )
        rows = list(
            self._db.scalars(
                select(WebsiteSession)
                .where(WebsiteSession.case_id == case_id)
                .order_by(WebsiteSession.created_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return rows, int(total)

    def transition(
        self,
        *,
        session: WebsiteSession,
        target_status: str,
        actor_id: uuid.UUID,
        reason: str = "",
        ip_address: str | None = None,
    ) -> WebsiteSession:
        allowed = ALLOWED_SESSION_TRANSITIONS.get(session.status, frozenset())
        if target_status not in allowed:
            raise ConflictError(
                f"Invalid website session transition '{session.status}' -> '{target_status}'."
            )
        prev = session.status
        session.status = target_status
        if target_status == "running" and session.started_at is None:
            session.started_at = datetime.now(UTC)
        if target_status in {"completed", "failed", "stopped"}:
            session.completed_at = datetime.now(UTC)
        if target_status == "stopped":
            session.stopped_by = actor_id

        self._db.add(
            WebsiteInteractionEvent(
                session_id=session.id,
                event_type=f"session.{target_status}",
                page_url=session.target_url,
                detail=reason.strip() or f"Transitioned {prev} -> {target_status}.",
            )
        )
        self._audit.record(
            action=f"website.session.{target_status}",
            actor_user_id=actor_id,
            case_id=session.case_id,
            resource_type="website_session",
            resource_id=str(session.id),
            ip_address=ip_address,
            metadata={"previous_status": prev, "new_status": target_status},
        )
        self._db.commit()
        self._db.refresh(session)
        return session

    def ingest_html_capture(
        self,
        *,
        session: WebsiteSession,
        html: str,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> dict[str, Any]:
        """Parse captured synthetic HTML, store SHA-256 DOM evidence, and save extractions."""
        adapter = get_website_adapter_registry().get(session.adapter_id)
        if adapter is None:
            raise NotFoundError(f"Website adapter '{session.adapter_id}' not found.")

        sanitized = sanitize_untrusted_text(
            html, source=f"website:{session.adapter_id}", max_length=65_536
        )
        capture = adapter.capture_evidence(html, session.target_url)
        dom_bytes = json.dumps(capture, indent=2).encode("utf-8")

        ev = self._evidence.upload_evidence(
            case_id=session.case_id,
            filename=f"{session.adapter_id}_capture.json",
            declared_mime_type="application/json",
            data=dom_bytes,
            evidence_type="website_dom_capture",
            collected_by=actor_id,
            ip_address=ip_address,
        )

        extracted_rows: list[WebsiteExtraction] = []
        title = str(capture.get("page_title", ""))
        seller = capture.get("seller", {})
        contact = capture.get("contact", {})

        pairs: list[tuple[str, str, str]] = [
            (
                "domain",
                str(seller.get("seller_domain", session.approved_domain)),
                "directly_observed",
            ),
            ("seller_name", str(seller.get("seller_name", "unresolved")), "unverified_claim"),
            ("email", str(contact.get("email", "unresolved")), "directly_observed"),
            ("phone", str(contact.get("phone", "unresolved")), "directly_observed"),
        ]
        for prod in capture.get("products", []):
            pairs.append(("product_name", str(prod.get("name", "")), "directly_observed"))

        for field_name, val, cls in pairs:
            if not val or val == "unresolved":
                continue
            row = WebsiteExtraction(
                session_id=session.id,
                case_id=session.case_id,
                evidence_id=ev.id,
                adapter_id=session.adapter_id,
                field_name=field_name,
                extracted_value=val,
                source_url=session.target_url,
                source_page_title=title,
                classification=cls,
                validation_status="validated",
            )
            self._db.add(row)
            extracted_rows.append(row)

        self._db.add(
            WebsiteInteractionEvent(
                session_id=session.id,
                event_type="extraction.completed",
                page_url=session.target_url,
                detail=f"Extracted {len(extracted_rows)} field(s); evidence SHA-256 recorded.",
                event_metadata={
                    "evidence_id": str(ev.id),
                    "risk_flags": list(sanitized.risk_flags),
                },
            )
        )
        self._db.commit()
        return {
            "evidence_id": str(ev.id),
            "sha256_hash": ev.sha256_hash,
            "extractions_count": len(extracted_rows),
            "risk_flags": list(sanitized.risk_flags),
        }

    def start_with_fixture_if_available(
        self,
        *,
        session: WebsiteSession,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> WebsiteSession:
        self.transition(
            session=session,
            target_status="running",
            actor_id=actor_id,
            reason="Session started by authorized investigator.",
            ip_address=ip_address,
        )
        fixture_path = _SITE_FIXTURES.get(session.adapter_id)
        if fixture_path and fixture_path.is_file():
            self.ingest_html_capture(
                session=session,
                html=fixture_path.read_text(encoding="utf-8"),
                actor_id=actor_id,
                ip_address=ip_address,
            )
        return session

    def list_events(self, session_id: uuid.UUID) -> list[WebsiteInteractionEvent]:
        return list(
            self._db.scalars(
                select(WebsiteInteractionEvent)
                .where(WebsiteInteractionEvent.session_id == session_id)
                .order_by(WebsiteInteractionEvent.created_at.asc())
            ).all()
        )

    def list_extractions(self, session_id: uuid.UUID) -> list[WebsiteExtraction]:
        return list(
            self._db.scalars(
                select(WebsiteExtraction)
                .where(WebsiteExtraction.session_id == session_id)
                .order_by(WebsiteExtraction.extracted_at.asc())
            ).all()
        )

    def list_session_evidence(self, session_id: uuid.UUID) -> list[Evidence]:
        ev_ids = list(
            self._db.scalars(
                select(WebsiteExtraction.evidence_id)
                .where(
                    WebsiteExtraction.session_id == session_id,
                    WebsiteExtraction.evidence_id.is_not(None),
                )
                .distinct()
            ).all()
        )
        if not ev_ids:
            return []
        return list(self._db.scalars(select(Evidence).where(Evidence.id.in_(ev_ids))).all())
