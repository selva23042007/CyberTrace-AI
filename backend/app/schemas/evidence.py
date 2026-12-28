"""Pydantic schemas for Evidence Vault (never exposes physical storage paths)."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class EvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    case_id: uuid.UUID
    message_id: uuid.UUID | None = None
    evidence_type: str
    file_name: str
    mime_type: str
    file_size: int
    sha256_hash: str
    collected_by: uuid.UUID | None = None
    collected_at: datetime
    integrity_status: str


class EvidenceVerificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    evidence_id: uuid.UUID
    verification_method: str
    expected_hash: str
    calculated_hash: str
    verification_result: str
    verified_by: uuid.UUID | None = None
    verified_at: datetime


class EvidenceExportItem(BaseModel):
    id: uuid.UUID
    file_name: str
    evidence_type: str
    mime_type: str
    file_size: int
    sha256_hash: str
    integrity_status: str
    collected_at: datetime


class EvidenceExportManifest(BaseModel):
    case_id: uuid.UUID
    generated_at: datetime
    item_count: int
    manifest_sha256: str
    notice: str = (
        "SHA-256 digests detect post-ingestion modification; they do not independently "
        "guarantee source authenticity or legal chain of custody."
    )
    items: list[EvidenceExportItem]
