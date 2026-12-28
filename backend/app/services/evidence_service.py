"""Evidence Vault service: upload, SHA-256 hashing, storage, verification, and manifest export."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError, ConflictError, NotFoundError
from app.models.enums import IntegrityStatus, VerificationResult
from app.models.evidence import Evidence, EvidenceVerification
from app.repositories.conversation_repository import ConversationRepository, MessageRepository
from app.repositories.evidence_repository import EvidenceRepository
from app.schemas.evidence import EvidenceExportItem, EvidenceExportManifest
from app.security.file_validation import validate_evidence_upload
from app.security.hashing import sha256_bytes, sha256_canonical_json, verify_sha256_digest
from app.services.audit_service import AuditService
from app.services.storage import get_evidence_storage


class EvidenceService:
    def __init__(self, db: Session) -> None:
        self._db = db
        self._evidence = EvidenceRepository(db)
        self._messages = MessageRepository(db)
        self._conversations = ConversationRepository(db)
        self._audit = AuditService(db)

    def _validate_message_belongs_to_case(
        self, *, case_id: uuid.UUID, message_id: uuid.UUID | None
    ) -> None:
        if message_id is None:
            return
        message = self._messages.get_by_id(message_id)
        if message is None:
            raise NotFoundError("Linked source message not found.")
        conversation = self._conversations.get_by_id(message.conversation_id)
        if conversation is None or conversation.case_id != case_id:
            raise AppError(
                "Linked message does not belong to the specified case.",
                code="CROSS_CASE_REFERENCE_DENIED",
            )

    def register_evidence(
        self,
        *,
        case_id: uuid.UUID,
        evidence_type: str,
        file_name: str,
        storage_location: str,
        mime_type: str,
        file_size: int,
        sha256_hash: str,
        collected_by: uuid.UUID | None = None,
        message_id: uuid.UUID | None = None,
    ) -> Evidence:
        """Backward-compatible metadata registration used by Task 02 DB tests."""
        normalized_hash = sha256_hash.strip().lower()
        if len(normalized_hash) != 64:
            raise AppError("SHA-256 hash must be 64 hex characters.", code="INVALID_HASH")

        item = Evidence(
            case_id=case_id,
            message_id=message_id,
            evidence_type=evidence_type.strip(),
            file_name=file_name.strip(),
            storage_location=storage_location.strip(),
            mime_type=mime_type.strip(),
            file_size=file_size,
            sha256_hash=normalized_hash,
            collected_by=collected_by,
            integrity_status=IntegrityStatus.RECORDED.value,
        )
        try:
            self._evidence.add(item)
            self._audit.record(
                action="evidence.register",
                actor_user_id=collected_by,
                case_id=case_id,
                resource_type="evidence",
                resource_id=str(item.id),
                metadata={"sha256_hash": normalized_hash},
            )
            self._db.commit()
        except IntegrityError as exc:
            self._db.rollback()
            raise ConflictError("Evidence record failed database constraints.") from exc
        self._db.refresh(item)
        return item

    def upload_evidence(
        self,
        *,
        case_id: uuid.UUID,
        filename: str,
        declared_mime_type: str | None,
        data: bytes,
        evidence_type: str,
        collected_by: uuid.UUID,
        message_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> Evidence:
        settings = get_settings()
        validated = validate_evidence_upload(
            filename=filename,
            declared_mime_type=declared_mime_type,
            data=data,
            max_size_bytes=settings.evidence_max_file_size_bytes,
        )
        self._validate_message_belongs_to_case(case_id=case_id, message_id=message_id)

        digest = sha256_bytes(data)
        storage = get_evidence_storage(settings)
        storage_key = storage.put_bytes(data)

        item = Evidence(
            case_id=case_id,
            message_id=message_id,
            evidence_type=evidence_type.strip() or "artifact",
            file_name=validated.safe_filename,
            storage_location=storage_key,
            mime_type=validated.mime_type,
            file_size=validated.size_bytes,
            sha256_hash=digest,
            collected_by=collected_by,
            integrity_status=IntegrityStatus.RECORDED.value,
        )
        try:
            self._evidence.add(item)
            self._audit.record(
                action="evidence.upload",
                actor_user_id=collected_by,
                case_id=case_id,
                resource_type="evidence",
                resource_id=str(item.id),
                ip_address=ip_address,
                metadata={
                    "mime_type": validated.mime_type,
                    "file_size": validated.size_bytes,
                    "sha256_hash": digest,
                },
            )
            self._db.commit()
        except IntegrityError as exc:
            self._db.rollback()
            raise ConflictError("Evidence metadata persistence failed.") from exc
        self._db.refresh(item)
        return item

    def get_by_id(self, evidence_id: uuid.UUID) -> Evidence:
        item = self._evidence.get_by_id(evidence_id)
        if item is None:
            raise NotFoundError("Evidence item not found.")
        return item

    def list_by_case(
        self, *, case_id: uuid.UUID, page: int = 1, page_size: int = 20
    ) -> tuple[list[Evidence], int]:
        return self._evidence.list_by_case_paginated(
            case_id=case_id, page=page, page_size=page_size
        )

    def download_bytes(
        self,
        *,
        item: Evidence,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> bytes:
        storage = get_evidence_storage()
        payload = storage.get_bytes(item.storage_location)
        self._audit.record(
            action="evidence.download",
            actor_user_id=actor_id,
            case_id=item.case_id,
            resource_type="evidence",
            resource_id=str(item.id),
            ip_address=ip_address,
        )
        self._db.commit()
        return payload

    def verify_hash(
        self,
        *,
        evidence_id: uuid.UUID,
        calculated_hash: str,
        verified_by: uuid.UUID | None = None,
        verification_method: str = "sha256",
        ip_address: str | None = None,
    ) -> EvidenceVerification:
        item = self.get_by_id(evidence_id)
        normalized_calc = calculated_hash.strip().lower()
        matched = verify_sha256_digest(normalized_calc, item.sha256_hash)
        result = VerificationResult.MATCH if matched else VerificationResult.MISMATCH
        item.integrity_status = (
            IntegrityStatus.VERIFIED.value if matched else IntegrityStatus.MISMATCH.value
        )

        verification = EvidenceVerification(
            evidence_id=item.id,
            verification_method=verification_method,
            expected_hash=item.sha256_hash,
            calculated_hash=normalized_calc,
            verification_result=result.value,
            verified_by=verified_by,
        )
        self._evidence.add_verification(verification)
        self._audit.record(
            action="evidence.verify",
            outcome="success" if matched else "failure",
            actor_user_id=verified_by,
            case_id=item.case_id,
            resource_type="evidence",
            resource_id=str(item.id),
            ip_address=ip_address,
            metadata={"verification_result": result.value},
        )
        self._db.commit()
        self._db.refresh(verification)
        return verification

    def verify_stored_evidence(
        self,
        *,
        item: Evidence,
        verified_by: uuid.UUID,
        ip_address: str | None = None,
    ) -> EvidenceVerification:
        storage = get_evidence_storage()
        if not storage.exists(item.storage_location):
            item.integrity_status = IntegrityStatus.UNAVAILABLE.value
            verification = EvidenceVerification(
                evidence_id=item.id,
                verification_method="sha256_storage_read",
                expected_hash=item.sha256_hash,
                calculated_hash="0" * 64,
                verification_result=VerificationResult.ERROR.value,
                verified_by=verified_by,
            )
            self._evidence.add_verification(verification)
            self._audit.record(
                action="evidence.verify",
                outcome="failure",
                actor_user_id=verified_by,
                case_id=item.case_id,
                resource_type="evidence",
                resource_id=str(item.id),
                ip_address=ip_address,
                metadata={"verification_result": "unavailable"},
            )
            self._db.commit()
            self._db.refresh(verification)
            return verification

        actual_hash = sha256_bytes(storage.get_bytes(item.storage_location))
        return self.verify_hash(
            evidence_id=item.id,
            calculated_hash=actual_hash,
            verified_by=verified_by,
            verification_method="sha256_storage_read",
            ip_address=ip_address,
        )

    def list_verifications(self, evidence_id: uuid.UUID) -> list[EvidenceVerification]:
        return self._evidence.list_verifications(evidence_id)

    def build_export_manifest(
        self,
        *,
        case_id: uuid.UUID,
        actor_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> EvidenceExportManifest:
        items = self._evidence.list_by_case(case_id)
        export_items = [
            EvidenceExportItem(
                id=i.id,
                file_name=i.file_name,
                evidence_type=i.evidence_type,
                mime_type=i.mime_type,
                file_size=i.file_size,
                sha256_hash=i.sha256_hash,
                integrity_status=i.integrity_status,
                collected_at=i.collected_at,
            )
            for i in items
        ]
        manifest_digest = sha256_canonical_json(
            [e.model_dump(mode="json") for e in export_items]
        )
        self._audit.record(
            action="evidence.export_manifest",
            actor_user_id=actor_id,
            case_id=case_id,
            resource_type="case",
            resource_id=str(case_id),
            ip_address=ip_address,
            metadata={"item_count": len(export_items), "manifest_sha256": manifest_digest},
        )
        self._db.commit()
        return EvidenceExportManifest(
            case_id=case_id,
            generated_at=datetime.now(UTC),
            item_count=len(export_items),
            manifest_sha256=manifest_digest,
            items=export_items,
        )
