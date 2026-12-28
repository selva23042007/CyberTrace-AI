"""Storage abstraction decoupling Evidence Vault from local disk / PostgreSQL / S3."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError, NotFoundError
from app.database.session import get_session_factory
from app.models.storage_object import StorageObject
from app.security.hashing import sha256_bytes


class EvidenceStorageBackend(Protocol):
    backend_name: str

    def put_bytes(self, data: bytes) -> str:
        """Persist raw bytes under an opaque key and return the opaque storage key."""
        ...

    def get_bytes(self, storage_key: str) -> bytes:
        """Retrieve raw bytes for a previously stored opaque key."""
        ...

    def exists(self, storage_key: str) -> bool: ...


class LocalEvidenceStorage:
    """Local filesystem storage organized by opaque UUID keys (never user filenames)."""

    backend_name = "local"

    def __init__(self, root_dir: str | Path) -> None:
        self._root = Path(root_dir).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    def _safe_resolve(self, storage_key: str) -> Path:
        if not storage_key or ".." in storage_key or storage_key.startswith(("/", "\\")):
            raise AppError("Invalid storage key.", code="INVALID_STORAGE_KEY")
        candidate = (self._root / storage_key).resolve()
        try:
            candidate.relative_to(self._root)
        except ValueError as exc:
            raise AppError("Storage path traversal blocked.", code="PATH_TRAVERSAL") from exc
        return candidate

    def put_bytes(self, data: bytes) -> str:
        year = datetime.now(UTC).year
        object_id = uuid.uuid4().hex
        key = f"{year}/{object_id}.bin"
        target = self._safe_resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        # Never overwrite an existing evidence object silently.
        with target.open("xb") as handle:
            handle.write(data)
        return key

    def get_bytes(self, storage_key: str) -> bytes:
        target = self._safe_resolve(storage_key)
        if not target.is_file():
            raise NotFoundError("Evidence artifact is unavailable in storage.")
        return target.read_bytes()

    def exists(self, storage_key: str) -> bool:
        try:
            return self._safe_resolve(storage_key).is_file()
        except AppError:
            return False


class PostgresEvidenceStorage:
    """Persistent PostgreSQL BYTEA storage for ephemeral-disk free-tier hosts (Render + Neon).

    Enforces per-object size limits and total storage quotas to stay safely inside
    free-tier database bounds.
    """

    backend_name = "postgres"

    def __init__(
        self,
        *,
        session_factory: sessionmaker[Session] | None = None,
        max_object_bytes: int = 10_485_760,
        quota_bytes: int = 262_144_000,
    ) -> None:
        self._session_factory = session_factory or get_session_factory()
        self._max_object_bytes = max_object_bytes
        self._quota_bytes = quota_bytes

    def _validate_key(self, storage_key: str) -> str:
        if not storage_key or ".." in storage_key or storage_key.startswith(("/", "\\")):
            raise AppError("Invalid storage key.", code="INVALID_STORAGE_KEY")
        return storage_key

    def put_bytes(self, data: bytes) -> str:
        size = len(data)
        if size == 0:
            raise AppError("Empty storage objects are not permitted.", code="EMPTY_FILE")
        if size > self._max_object_bytes:
            raise AppError(
                f"Object exceeds maximum allowed size ({self._max_object_bytes} bytes).",
                code="FILE_TOO_LARGE",
                status_code=413,
            )
        key = f"{datetime.now(UTC).year}/{uuid.uuid4().hex}.bin"
        digest = sha256_bytes(data)
        with self._session_factory() as db:
            used = int(
                db.scalar(select(func.coalesce(func.sum(StorageObject.size_bytes), 0))) or 0
            )
            if used + size > self._quota_bytes:
                raise AppError(
                    "Persistent PostgreSQL evidence storage quota exceeded.",
                    code="STORAGE_QUOTA_EXCEEDED",
                    status_code=507,
                )
            db.add(
                StorageObject(
                    storage_key=key,
                    data=data,
                    size_bytes=size,
                    sha256_hash=digest,
                )
            )
            db.commit()
        return key

    def get_bytes(self, storage_key: str) -> bytes:
        key = self._validate_key(storage_key)
        with self._session_factory() as db:
            obj = db.get(StorageObject, key)
            if obj is None:
                raise NotFoundError("Evidence artifact is unavailable in storage.")
            return bytes(obj.data)

    def exists(self, storage_key: str) -> bool:
        try:
            key = self._validate_key(storage_key)
        except AppError:
            return False
        with self._session_factory() as db:
            return (
                db.scalar(
                    select(StorageObject.storage_key).where(StorageObject.storage_key == key)
                )
                is not None
            )


_storage_override: EvidenceStorageBackend | None = None


def set_evidence_storage_override(backend: EvidenceStorageBackend | None) -> None:
    """Allow isolated test suites to inject a temporary storage backend."""
    global _storage_override
    _storage_override = backend


def get_evidence_storage(settings: Settings | None = None) -> EvidenceStorageBackend:
    if _storage_override is not None:
        return _storage_override
    cfg = settings or get_settings()
    if cfg.evidence_storage_backend == "postgres":
        return PostgresEvidenceStorage(
            max_object_bytes=cfg.evidence_max_file_size_bytes,
            quota_bytes=cfg.evidence_storage_quota_bytes,
        )
    return LocalEvidenceStorage(cfg.evidence_storage_dir)
