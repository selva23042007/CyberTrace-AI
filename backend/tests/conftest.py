"""Shared pytest fixtures supporting PostgreSQL-native (preferred/CI) and SQLite test modes.

Usage:
  PostgreSQL (recommended & required in CI):
    $env:TEST_DATABASE_URL = "postgresql+psycopg://<user>:<pass>@127.0.0.1:5544/cybertrace_test"
    $env:REQUIRE_POSTGRES_TESTS = "1"
    python -m pytest

Safety:
  Destructive cleanup (TRUNCATE / downgrade / drop) is REFUSED unless the target
  PostgreSQL database name explicitly contains "test".
"""

from __future__ import annotations

import os
import secrets
import subprocess
import sys
from collections.abc import Generator
from pathlib import Path
from urllib.parse import urlsplit

# Configure safe test environment BEFORE importing app modules.
_RAW_TEST_DB_URL = os.getenv("TEST_DATABASE_URL", "").strip()
_REQUIRE_PG = os.getenv("REQUIRE_POSTGRES_TESTS", "").strip().lower() in {"1", "true", "yes"}

if _REQUIRE_PG and not _RAW_TEST_DB_URL.startswith("postgresql"):
    raise RuntimeError(
        "REQUIRE_POSTGRES_TESTS=1 requires TEST_DATABASE_URL to point to an isolated "
        "PostgreSQL test database (never SQLite)."
    )

_EFFECTIVE_DB_URL = _RAW_TEST_DB_URL or "sqlite+pysqlite:///:memory:"
_IS_POSTGRES = _EFFECTIVE_DB_URL.startswith("postgresql")

os.environ["APP_ENV"] = "testing" if not _IS_POSTGRES else "development"
os.environ["JWT_SECRET_KEY"] = secrets.token_urlsafe(48)
os.environ["DATABASE_URL"] = _EFFECTIVE_DB_URL
os.environ["LOG_FORMAT"] = "text"
os.environ["CORS_ALLOWED_ORIGINS"] = "http://localhost:5173"
os.environ["TRUSTED_HOSTS"] = "testserver,localhost,127.0.0.1"
os.environ["ARGON2_TIME_COST"] = "1"
os.environ["ARGON2_MEMORY_COST_KIB"] = "8192"
os.environ["ARGON2_PARALLELISM"] = "1"
os.environ["EMAIL_PROVIDER"] = "dev_capture"
os.environ["RATE_LIMIT_LOGIN_MAX_ATTEMPTS"] = "20"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.database.base import Base
from app.database.session import get_db
from app.main import create_app
from app.models.user import Role, User
from app.security.password import hash_password
from app.security.rate_limit import get_rate_limiter
from app.security.rbac import DEFAULT_ROLE_DEFINITIONS
from app.services.email_service import get_dev_capture_email_provider

get_settings.cache_clear()

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _assert_safe_test_db_url(db_url: str) -> str:
    """Block destructive operations unless target DB name contains 'test'."""
    parsed = urlsplit(db_url)
    db_name = parsed.path.lstrip("/")
    if not db_name or "test" not in db_name.lower():
        raise RuntimeError(
            f"Refusing to run destructive test operations against database '{db_name}'. "
            "TEST_DATABASE_URL must target an isolated database whose name contains 'test'."
        )
    return db_name


@pytest.fixture(autouse=True)
def _reset_security_state() -> Generator[None, None, None]:
    """Reset in-memory rate limiter and dev email capture between tests."""
    get_rate_limiter().reset()
    get_dev_capture_email_provider().clear()
    yield
    get_rate_limiter().reset()
    get_dev_capture_email_provider().clear()


@pytest.fixture(scope="session")
def test_db_url() -> str:
    return _EFFECTIVE_DB_URL


@pytest.fixture(scope="session")
def is_postgres() -> bool:
    return _IS_POSTGRES


@pytest.fixture(scope="session")
def pg_engine(test_db_url: str, is_postgres: bool) -> Generator[Engine | None, None, None]:
    """Session-scoped PostgreSQL engine initialized via real Alembic migrations."""
    if not is_postgres:
        yield None
        return

    _assert_safe_test_db_url(test_db_url)

    env = os.environ.copy()
    env["DATABASE_URL"] = test_db_url
    env["APP_ENV"] = "development"
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Alembic upgrade head failed on PostgreSQL test DB:\n{proc.stdout}\n{proc.stderr}"
        )

    engine = create_engine(
        test_db_url,
        pool_pre_ping=True,
        pool_size=12,
        max_overflow=12,
        future=True,
    )
    with engine.connect() as conn:
        dialect = conn.dialect.name
        assert dialect == "postgresql", f"Expected postgresql dialect, got {dialect}"
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def db_session(
    pg_engine: Engine | None,
    is_postgres: bool,
) -> Generator[Session, None, None]:
    """Provide an isolated database session (PostgreSQL when TEST_DATABASE_URL is set)."""
    if is_postgres:
        assert pg_engine is not None
        insp = inspect(pg_engine)
        tables = [t for t in insp.get_table_names(schema="public") if t != "alembic_version"]
        with pg_engine.begin() as conn:
            if tables:
                quoted = ", ".join(f'"{t}"' for t in tables)
                conn.execute(text(f"TRUNCATE TABLE {quoted} RESTART IDENTITY CASCADE"))

        pg_session_local = sessionmaker(
            bind=pg_engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
        )
        session = pg_session_local()
        try:
            for name, description in DEFAULT_ROLE_DEFINITIONS.items():
                session.add(Role(name=name, description=description, is_system=True))
            session.commit()
            yield session
        finally:
            session.rollback()
            session.close()
        return

    # Isolated in-memory SQLite fallback (only when REQUIRE_POSTGRES_TESTS is not set).
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _enable_sqlite_fks(dbapi_conn, _) -> None:  # type: ignore[no-untyped-def]
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    testing_session_local = sessionmaker(
        bind=engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
    )
    session = testing_session_local()
    try:
        for name, description in DEFAULT_ROLE_DEFINITIONS.items():
            session.add(Role(name=name, description=description, is_system=True))
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """Provide a FastAPI TestClient wired to the isolated test DB session."""
    app = create_app(get_settings())

    def _override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def make_user(db_session: Session):  # type: ignore[no-untyped-def]
    """Factory fixture creating persisted users with explicit roles."""

    def _factory(
        *,
        email: str,
        password: str,
        full_name: str = "Synthetic Test User",
        roles: list[str] | None = None,
        is_active: bool = True,
    ) -> User:
        role_names = roles or ["viewer"]
        assigned_roles = [
            db_session.query(Role).filter(Role.name == name).one() for name in role_names
        ]
        user = User(
            email=email.strip().lower(),
            full_name=full_name,
            password_hash=hash_password(password),
            is_active=is_active,
            is_verified=True,
        )
        user.roles.extend(assigned_roles)
        db_session.add(user)
        db_session.commit()
        db_session.refresh(user)
        return user

    return _factory
