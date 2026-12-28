"""PostgreSQL-native integration tests verifying PG-specific types, locks, and migrations.

When REQUIRE_POSTGRES_TESTS=1 is set, these tests MUST run against PostgreSQL
and will FAIL (never silently skip) if PostgreSQL is not configured.
"""

from __future__ import annotations

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg
import pytest
from psycopg import sql
from sqlalchemy import Engine, create_engine, inspect, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.models.case import Case
from app.repositories.case_repository import CaseRepository

BACKEND_DIR = Path(__file__).resolve().parents[2]
REQUIRE_PG = os.getenv("REQUIRE_POSTGRES_TESTS", "").strip().lower() in {"1", "true", "yes"}


def _require_pg_or_skip(is_postgres: bool) -> None:
    if not is_postgres:
        if REQUIRE_PG:
            pytest.fail("REQUIRE_POSTGRES_TESTS=1 but suite is not running on PostgreSQL.")
        pytest.skip("PostgreSQL TEST_DATABASE_URL not set; skipping PG-native check.")


def _swap_db_name(db_url: str, new_db: str) -> str:
    parts = urlsplit(db_url)
    return urlunsplit((parts.scheme, parts.netloc, f"/{new_db}", parts.query, parts.fragment))


def test_running_against_postgresql_not_sqlite(db_session: Session, is_postgres: bool) -> None:
    _require_pg_or_skip(is_postgres)
    assert db_session.get_bind().dialect.name == "postgresql"
    version_str = db_session.execute(text("SELECT version()")).scalar_one()
    assert "PostgreSQL" in version_str


def test_postgres_column_types_uuid_jsonb_timestamptz(
    db_session: Session, is_postgres: bool
) -> None:
    _require_pg_or_skip(is_postgres)
    rows = db_session.execute(
        text(
            """
            SELECT table_name, column_name, data_type
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND (
                (table_name = 'cases' AND column_name IN ('id', 'created_at'))
                OR (table_name = 'case_activities' AND column_name = 'metadata_json')
                OR (table_name = 'audit_logs' AND column_name = 'metadata_json')
                OR (table_name = 'connector_events' AND column_name = 'event_payload')
                OR (table_name = 'messages' AND column_name = 'source_metadata')
              )
            """
        )
    ).fetchall()
    type_map = {(t, c): dt for t, c, dt in rows}
    assert type_map[("cases", "id")] == "uuid"
    assert type_map[("cases", "created_at")] == "timestamp with time zone"
    assert type_map[("case_activities", "metadata_json")] == "jsonb"
    assert type_map[("audit_logs", "metadata_json")] == "jsonb"
    assert type_map[("connector_events", "event_payload")] == "jsonb"
    assert type_map[("messages", "source_metadata")] == "jsonb"


def test_postgres_partial_unique_index_and_composite_fks_in_catalog(
    db_session: Session, is_postgres: bool
) -> None:
    _require_pg_or_skip(is_postgres)
    idx_def = db_session.execute(
        text(
            """
            SELECT indexdef FROM pg_indexes
            WHERE schemaname = 'public' AND indexname = 'uq_case_members_active_case_user'
            """
        )
    ).scalar_one_or_none()
    assert idx_def is not None
    assert "UNIQUE" in idx_def.upper()
    assert "is_active" in idx_def

    comp_fks = {
        row[0]
        for row in db_session.execute(
            text(
                """
                SELECT conname FROM pg_constraint
                WHERE contype = 'f' AND conname LIKE 'fk_relationships_%same_case'
                """
            )
        ).fetchall()
    }
    assert comp_fks == {
        "fk_relationships_source_same_case",
        "fk_relationships_target_same_case",
    }


def test_postgres_concurrent_case_reference_generation(
    pg_engine: Engine | None, is_postgres: bool
) -> None:
    _require_pg_or_skip(is_postgres)
    assert pg_engine is not None
    factory = sessionmaker(bind=pg_engine, autocommit=False, autoflush=False)

    def _allocate(_: int) -> str:
        with factory() as session:
            ref = CaseRepository(session).next_case_reference(2026)
            session.commit()
            return ref

    with ThreadPoolExecutor(max_workers=10) as pool:
        refs = list(pool.map(_allocate, range(10)))

    assert len(refs) == 10
    assert len(set(refs)) == 10
    assert all(r.startswith("CYB-2026-") for r in refs)


def test_postgres_transaction_rollback_leaves_no_committed_rows(
    db_session: Session,
    is_postgres: bool,
    make_user,  # type: ignore[no-untyped-def]
) -> None:
    _require_pg_or_skip(is_postgres)
    user = make_user(email="rollback@example.org", password="StrongPassword1", roles=["admin"])

    case = Case(
        case_reference="CYB-2026-999999",
        title="Must Roll Back",
        case_type="sandbox",
        created_by=user.id,
    )
    db_session.add(case)
    db_session.flush()
    db_session.rollback()

    found = db_session.scalar(select(Case).where(Case.case_reference == "CYB-2026-999999"))
    assert found is None


def test_postgres_alembic_fresh_upgrade_downgrade_reupgrade(
    test_db_url: str, is_postgres: bool
) -> None:
    _require_pg_or_skip(is_postgres)
    base_db = urlsplit(test_db_url).path.lstrip("/")
    assert "test" in base_db.lower()
    mig_db = f"{base_db}_mig_check"

    admin_conn_str = _swap_db_name(test_db_url, "postgres").replace(
        "postgresql+psycopg://", "postgresql://"
    )
    mig_url = _swap_db_name(test_db_url, mig_db)

    with psycopg.connect(admin_conn_str, autocommit=True) as conn:
        conn.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(mig_db)))
        conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(mig_db)))

    try:
        env = os.environ.copy()
        env["DATABASE_URL"] = mig_url
        env["APP_ENV"] = "development"

        up1 = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=BACKEND_DIR,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert up1.returncode == 0, up1.stderr

        mig_engine = create_engine(mig_url)
        try:
            tables_head = set(inspect(mig_engine).get_table_names(schema="public"))
            assert len(tables_head - {"alembic_version"}) == 46
        finally:
            mig_engine.dispose()

        down = subprocess.run(
            [sys.executable, "-m", "alembic", "downgrade", "0001_initial_foundation"],
            cwd=BACKEND_DIR,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert down.returncode == 0, down.stderr

        mig_engine = create_engine(mig_url)
        try:
            tables_base = set(inspect(mig_engine).get_table_names(schema="public"))
            assert tables_base - {"alembic_version"} == {
                "roles",
                "users",
                "user_roles",
                "audit_logs",
            }
        finally:
            mig_engine.dispose()

        up2 = subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=BACKEND_DIR,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert up2.returncode == 0, up2.stderr

        mig_engine = create_engine(mig_url)
        try:
            tables_head_again = set(inspect(mig_engine).get_table_names(schema="public"))
            assert len(tables_head_again - {"alembic_version"}) == 46
        finally:
            mig_engine.dispose()
    finally:
        with psycopg.connect(admin_conn_str, autocommit=True) as conn:
            conn.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                "WHERE datname = %s AND pid <> pg_backend_pid()",
                (mig_db,),
            )
            conn.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(mig_db)))
