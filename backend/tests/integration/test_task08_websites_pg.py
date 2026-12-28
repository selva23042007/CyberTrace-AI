"""PostgreSQL-native integration tests for Task 08: Website Adapters, SSRF & Sessions."""

from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.models.audit_log import AuditLog
from app.models.case import Case
from app.models.enums import CasePriority, CaseStatus
from app.security.ssrf import validate_navigation_url
from app.services.storage import LocalEvidenceStorage, set_evidence_storage_override
from app.websites.adapter_a import EcommerceAdapterA
from app.websites.adapter_b import EcommerceAdapterB

TEST_PASSWORD = "CyberTrace#Strong2026!"
REPO_ROOT = Path(__file__).resolve().parents[3]


def _login_headers(client: TestClient, email: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": TEST_PASSWORD})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _seed_case(db_session: Session, *, owner_id: uuid.UUID, suffix: str = "080001") -> Case:
    case = Case(
        case_reference=f"CYB-2026-{suffix}",
        title=f"Website Intel Case {suffix}",
        description="Synthetic website automation test case.",
        case_type="ecommerce_fraud",
        priority=CasePriority.HIGH.value,
        status=CaseStatus.OPEN.value,
        created_by=owner_id,
    )
    db_session.add(case)
    db_session.commit()
    db_session.refresh(case)
    return case


@pytest.fixture()
def isolated_storage(tmp_path: Path):
    storage = LocalEvidenceStorage(tmp_path / "web_evidence")
    set_evidence_storage_override(storage)
    try:
        yield storage
    finally:
        set_evidence_storage_override(None)


def test_ssrf_blocks_localhost_private_ip_metadata_and_unapproved_domains() -> None:
    blocked_urls = [
        "http://localhost/admin",
        "http://127.0.0.1:8000/api/health",
        "http://10.0.0.5/internal",
        "http://192.168.1.1/",
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "file:///etc/passwd",
        "https://evil-unapproved.example.com/",
    ]
    for url in blocked_urls:
        with pytest.raises(AppError) as exc_info:
            validate_navigation_url(url)
        assert exc_info.value.code == "SSRF_BLOCKED", f"Expected SSRF_BLOCKED for {url}"

    # Approved synthetic domains pass.
    assert (
        validate_navigation_url("https://apexdemo-test.example.org/index.html")
        == "https://apexdemo-test.example.org/index.html"
    )
    assert (
        validate_navigation_url("https://novamart-test.example.org/index.html")
        == "https://novamart-test.example.org/index.html"
    )


def test_two_synthetic_websites_have_distinct_dom_and_extract_cleanly() -> None:
    html_a = (REPO_ROOT / "test-sites" / "site_a" / "index.html").read_text(encoding="utf-8")
    html_b = (REPO_ROOT / "test-sites" / "site_b" / "index.html").read_text(encoding="utf-8")

    adapter_a = EcommerceAdapterA()
    adapter_b = EcommerceAdapterB()

    struct_a = adapter_a.discover_structure(html_a)
    struct_b = adapter_b.discover_structure(html_b)
    assert struct_a["layout_type"] == "table_catalogue"
    assert struct_b["layout_type"] == "dynamic_cards"

    prods_a = adapter_a.extract_product_list(html_a, "https://apexdemo-test.example.org/")
    prods_b = adapter_b.extract_product_list(html_b, "https://novamart-test.example.org/")
    assert len(prods_a) == 2
    assert len(prods_b) == 2
    assert prods_a[0]["name"] == "Demo Wireless Headset"
    assert prods_b[0]["name"] == "Synthetic Bluetooth Speaker"

    seller_a = adapter_a.extract_seller_information(html_a, "https://apexdemo-test.example.org/")
    seller_b = adapter_b.extract_seller_information(html_b, "https://novamart-test.example.org/")
    assert "ApexDemo Traders" in seller_a["seller_name"]
    assert "NovaMart Synthetic Vendor" in seller_b["seller_name"]


def test_website_session_lifecycle_evidence_hash_and_auth(
    client: TestClient,
    db_session: Session,
    make_user,  # type: ignore[no-untyped-def]
    isolated_storage,  # type: ignore[no-untyped-def]
) -> None:
    senior = make_user(
        email="senior-web@example.org",
        password=TEST_PASSWORD,
        roles=["senior_investigator"],
    )
    other = make_user(
        email="other-web@example.org",
        password=TEST_PASSWORD,
        roles=["investigator"],
    )
    case = _seed_case(db_session, owner_id=senior.id, suffix="080001")
    headers = _login_headers(client, senior.email)
    headers_other = _login_headers(client, other.email)

    # Adapter discovery & honest Playwright status.
    adapters_resp = client.get("/api/v1/website-adapters", headers=headers)
    assert adapters_resp.status_code == 200
    assert len(adapters_resp.json()["data"]) == 2

    status_resp = client.get("/api/v1/website-adapters/status", headers=headers)
    assert status_resp.status_code == 200
    assert "playwright" in status_resp.json()["data"]

    # SSRF target rejected on session creation.
    bad_create = client.post(
        f"/api/v1/cases/{case.id}/website-sessions",
        headers=headers,
        json={
            "adapter_id": "ecommerce_a",
            "target_url": "http://127.0.0.1:8080/internal",
            "purpose": "SSRF check",
        },
    )
    assert bad_create.status_code == 400

    # Valid session: start -> extract -> store SHA-256 evidence -> pause -> resume -> stop.
    create_resp = client.post(
        f"/api/v1/cases/{case.id}/website-sessions",
        headers=headers,
        json={
            "adapter_id": "ecommerce_a",
            "target_url": "https://apexdemo-test.example.org/index.html",
            "purpose": "Authorized Site A QA capture",
        },
    )
    assert create_resp.status_code == 201, create_resp.text
    sid = create_resp.json()["data"]["id"]

    # Cross-case investigator denied (non-disclosing 404).
    assert client.get(f"/api/v1/website-sessions/{sid}", headers=headers_other).status_code == 404

    start_resp = client.post(f"/api/v1/website-sessions/{sid}/start", headers=headers)
    assert start_resp.status_code == 200
    assert start_resp.json()["data"]["status"] == "running"

    ev_resp = client.get(f"/api/v1/website-sessions/{sid}/evidence", headers=headers)
    assert ev_resp.status_code == 200
    ev_items = ev_resp.json()["data"]
    assert len(ev_items) == 1
    assert len(ev_items[0]["sha256_hash"]) == 64

    ext_resp = client.get(f"/api/v1/website-sessions/{sid}/extracted-data", headers=headers)
    assert ext_resp.status_code == 200
    assert len(ext_resp.json()["data"]) >= 4

    assert client.post(f"/api/v1/website-sessions/{sid}/pause", headers=headers).status_code == 200
    assert client.post(f"/api/v1/website-sessions/{sid}/resume", headers=headers).status_code == 200
    assert client.post(f"/api/v1/website-sessions/{sid}/stop", headers=headers).status_code == 200

    # Stopped session cannot resume (409).
    assert client.post(f"/api/v1/website-sessions/{sid}/resume", headers=headers).status_code == 409

    # Audit trail persisted.
    actions = {
        a.action
        for a in db_session.scalars(select(AuditLog).where(AuditLog.case_id == case.id)).all()
    }
    assert {
        "website.session.create",
        "website.session.running",
        "website.session.paused",
        "website.session.stopped",
        "evidence.upload",
    }.issubset(actions)
