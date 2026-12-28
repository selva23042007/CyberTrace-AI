"""Repositories for preserved evidence records and hash verifications."""

from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.evidence import Evidence, EvidenceVerification


class EvidenceRepository:
    def __init__(self, db: Session) -> None:
        self._db = db

    def get_by_id(self, evidence_id: uuid.UUID) -> Evidence | None:
        return self._db.get(Evidence, evidence_id)

    def list_by_case(self, case_id: uuid.UUID) -> list[Evidence]:
        stmt = (
            select(Evidence)
            .where(Evidence.case_id == case_id)
            .order_by(Evidence.collected_at.desc())
        )
        return list(self._db.scalars(stmt).all())

    def list_by_case_paginated(
        self,
        *,
        case_id: uuid.UUID,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Evidence], int]:
        total = (
            self._db.scalar(
                select(func.count()).select_from(Evidence).where(Evidence.case_id == case_id)
            )
            or 0
        )
        rows = list(
            self._db.scalars(
                select(Evidence)
                .where(Evidence.case_id == case_id)
                .order_by(Evidence.collected_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            ).all()
        )
        return rows, int(total)

    def list_verifications(self, evidence_id: uuid.UUID) -> list[EvidenceVerification]:
        return list(
            self._db.scalars(
                select(EvidenceVerification)
                .where(EvidenceVerification.evidence_id == evidence_id)
                .order_by(EvidenceVerification.verified_at.desc())
            ).all()
        )

    def add(self, evidence: Evidence) -> Evidence:
        self._db.add(evidence)
        self._db.flush()
        return evidence

    def add_verification(self, verification: EvidenceVerification) -> EvidenceVerification:
        self._db.add(verification)
        self._db.flush()
        return verification
