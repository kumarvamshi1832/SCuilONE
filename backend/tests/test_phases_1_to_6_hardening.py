"""Phases 1-6 Hardening & E2E Verification Suite for SCuilONE Backend.

Uses the isolated `db_engine` and `db_session` fixtures from `tests/conftest.py`
(never the real DATABASE_URL engine). Supports both default SQLite and PostgreSQL
via TEST_DATABASE_URL.

Run on Windows:
    set SCUILONE_DISABLE_LIVE_SMTP=1
    python -m pytest -v tests/test_phases_1_to_6_hardening.py
"""

import importlib
import logging
import os
import pkgutil
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

os.environ.setdefault("SCUILONE_DISABLE_LIVE_SMTP", "1")
os.environ.setdefault("SCUILONE_ENV", "test")

import pytest
from fastapi.testclient import TestClient

from app.core import dependencies as core_deps
from app.core import industry_modules as core_modules
from app.core import permissions as core_perms
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.account import Account
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.deal import Deal
from app.models.industry_pack import IndustryPack
from app.models.lead import Lead
from app.models.permission import Permission
from app.models.refresh_session import RefreshSession
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.software_contract import SoftwareContract
from app.models.software_contract_milestone import SoftwareContractMilestone
from app.models.software_estimate import SoftwareEstimate
from app.models.software_estimate_item import SoftwareEstimateItem
from app.models.software_invoice import SoftwareInvoice, SoftwareInvoiceItem
from app.models.software_project import SoftwareProject
from app.models.software_requirement import SoftwareRequirement
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole
from app.routes.customer_portal import make_access_token
from app.services.software_automation import (
    on_software_contract_signed,
    on_software_estimate_accepted,
)
from app.worker.jobs import lead_first_response_alerts_job


@pytest.fixture()
def isolated_client(db_session):
    """TestClient with get_db overridden on every app.routes.* module to use db_session."""
    import app.routes as routes_pkg

    def _override_db():
        yield db_session

    overrides = {
        core_deps.get_db: _override_db,
        core_modules.get_db: _override_db,
        core_perms.get_db: _override_db,
    }
    for _importer, modname, _ispkg in pkgutil.iter_modules(routes_pkg.__path__):
        mod = importlib.import_module(f"app.routes.{modname}")
        if hasattr(mod, "get_db"):
            overrides[mod.get_db] = _override_db

    app.dependency_overrides.clear()
    app.dependency_overrides.update(overrides)
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _setup_software_tenant(db):
    slug = f"sw-hard-{uuid.uuid4().hex[:6]}"
    tenant = Tenant(
        id=uuid.uuid4(),
        name="Hardening Software Corp",
        industry="Software Services",
        status="Active",
    )
    db.add(tenant)
    db.flush()

    pack = db.query(IndustryPack).filter(IndustryPack.pack_key == "software").first()
    if not pack:
        pack = IndustryPack(
            id=uuid.uuid4(),
            pack_key="software",
            name="Software Services",
            description="Software Services Pack",
            version="1.0.0",
            is_active=True,
            default_config={
                "enabled_modules": [
                    "leads", "contacts", "accounts", "deals", "activities", "documents",
                    "software_requirements", "software_estimates", "software_contracts",
                    "software_projects", "software_invoices", "software_delivery_reports",
                ]
            },
        )
        db.add(pack)
        db.flush()

    db.add(
        TenantIndustryConfig(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            industry_pack_id=pack.id,
            overrides={
                "enabled_modules": [
                    "leads", "contacts", "accounts", "deals", "activities", "documents",
                    "software_requirements", "software_estimates", "software_contracts",
                    "software_projects", "software_invoices", "software_delivery_reports",
                ],
                "settings": {
                    "auto_create_project_on_contract_sign": True,
                    "auto_create_contract_on_estimate_accept": True,
                    "public_lead_capture_slug": slug,
                    "lead_sla_hours": 2,
                },
            },
        )
    )

    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="Lead Engineer",
        email=f"eng-{uuid.uuid4().hex[:6]}@example.com",
        password=hash_password("Pass@12345"),
        status="Active",
    )
    db.add(user)
    db.flush()

    role = db.query(Role).filter(Role.name == "Tenant Owner").first()
    if not role:
        role = Role(id=uuid.uuid4(), name="Tenant Owner")
        db.add(role)
        db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))

    needed_perms = [
        "lead.create", "lead.view", "lead.update", "lead.delete",
        "contact.create", "contact.view", "contact.update",
        "deal.view", "deal.create",
        "document.view", "document.create",
        "software_requirement.create", "software_requirement.view", "software_requirement.update",
        "software_estimate.create", "software_estimate.view", "software_estimate.update",
        "software_contract.create", "software_contract.view", "software_contract.update",
        "software_project.create", "software_project.view", "software_project.update",
        "software_invoice.create", "software_invoice.view", "software_invoice.update",
        "activity.view",
        "software_delivery_report.view",
        "report.view",
    ]
    for pname in needed_perms:
        perm = db.query(Permission).filter(Permission.name == pname).first()
        if not perm:
            perm = Permission(id=uuid.uuid4(), name=pname, description=pname)
            db.add(perm)
            db.flush()
        exists_rp = (
            db.query(RolePermission)
            .filter(RolePermission.role_id == role.id, RolePermission.permission_id == perm.id)
            .first()
        )
        if not exists_rp:
            db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    sid = uuid.uuid4()
    db.add(
        RefreshSession(
            family_id=sid,
            user_id=user.id,
            tenant_id=tenant.id,
            token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
            revoked=False,
        )
    )
    db.commit()
    token = create_access_token({
        "user_id": str(user.id),
        "tenant_id": str(tenant.id),
        "email": user.email,
        "mfa_verified": True,
        "token_type": "access",
        "sid": str(sid),
    })
    return tenant, user, {"Authorization": f"Bearer {token}"}


def test_phase1_env_example_requirements_and_cors_warning(monkeypatch, caplog):
    root = Path(__file__).resolve().parents[1]
    env_example = root / ".env.example"
    assert env_example.exists(), ".env.example must exist"
    content = env_example.read_text(encoding="utf-8")
    for key in (
        "DATABASE_URL=",
        "JWT_SECRET_KEY=",
        "CORS_ORIGINS=",
        "MFA_ENCRYPTION_KEY=",
        "PLATFORM_BOOTSTRAP_TOKEN=",
        "EMAIL_WEBHOOK_SECRET=",
    ):
        assert key in content

    req_txt = (root / "requirements.txt").read_text(encoding="utf-8")
    assert "reportlab==" in req_txt

    # Verify startup warning logic when SCUILONE_ENV=production & localhost in CORS_ORIGINS
    import app.main as main_mod
    monkeypatch.setenv("SCUILONE_ENV", "production")
    monkeypatch.setattr(main_mod._settings, "CORS_ORIGINS", "http://localhost:5173")
    with caplog.at_level(logging.WARNING, logger="scuilone.startup"):
        importlib.reload(main_mod)
    assert any("localhost" in rec.message for rec in caplog.records)


def test_phase1_portal_contract_sign_state_machine_and_side_effects(db_session, isolated_client):
    tenant, user, _ = _setup_software_tenant(db_session)
    acct = Account(id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, name="Portal Client Co", status="Active")
    db_session.add(acct)
    db_session.flush()

    contact = Contact(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        account_id=acct.id,
        full_name="Portal Signer",
        email=f"signer-{uuid.uuid4().hex[:6]}@example.com",
        assigned_to=user.id,
    )
    db_session.add(contact)
    db_session.flush()

    seed_req = SoftwareRequirement(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        contact_id=contact.id,
        title="Portal Req",
        description="Portal req",
        software_type="Web Application",
        currency="INR",
        priority="High",
        status="Approved",
    )
    db_session.add(seed_req)
    db_session.flush()
    seed_est_d = SoftwareEstimate(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        assigned_to=user.id,
        software_requirement_id=seed_req.id,
        contact_id=contact.id,
        estimate_number=f"EST-D-{uuid.uuid4().hex[:4]}",
        title="Draft Est",
        billing_type="Fixed Price",
        subtotal=Decimal("50000"),
        tax_amount=Decimal("0"),
        total_amount=Decimal("50000"),
        status="Accepted",
    )
    seed_est_s = SoftwareEstimate(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        assigned_to=user.id,
        software_requirement_id=seed_req.id,
        contact_id=contact.id,
        estimate_number=f"EST-S-{uuid.uuid4().hex[:4]}",
        title="Sent Est",
        billing_type="Fixed Price",
        subtotal=Decimal("50000"),
        tax_amount=Decimal("0"),
        total_amount=Decimal("50000"),
        status="Accepted",
    )
    db_session.add_all([seed_est_d, seed_est_s])
    db_session.flush()

    draft_contract = SoftwareContract(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        assigned_to=user.id,
        software_estimate_id=seed_est_d.id,
        contact_id=contact.id,
        contract_number=f"CON-D-{uuid.uuid4().hex[:4]}",
        title="Draft Contract",
        billing_type="Fixed Price",
        contract_value=Decimal("50000"),
        status="Draft",
        scope_of_work="Draft scope",
        deliverables="Draft deliverables",
    )
    sent_contract = SoftwareContract(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        assigned_to=user.id,
        software_estimate_id=seed_est_s.id,
        contact_id=contact.id,
        contract_number=f"CON-S-{uuid.uuid4().hex[:4]}",
        title="Sent Contract",
        billing_type="Fixed Price",
        contract_value=Decimal("50000"),
        status="Sent",
        scope_of_work="Sent scope",
        deliverables="Sent deliverables",
    )
    db_session.add_all([draft_contract, sent_contract])
    db_session.flush()

    ms = SoftwareContractMilestone(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        contract_id=sent_contract.id,
        name="30% Advance",
        percentage=Decimal("30"),
        amount=Decimal("15000"),
        status="Pending",
        sequence=1,
    )
    db_session.add(ms)

    p_user = CustomerPortalUser(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        account_id=acct.id,
        contact_id=contact.id,
        email=contact.email,
        password_hash=hash_password("Pass@12345"),
        status="Active",
    )
    db_session.add(p_user)
    db_session.commit()

    portal_tok = make_access_token(p_user)
    p_headers = {"Authorization": f"Bearer {portal_tok}"}

    # Draft must be rejected with 409
    r_draft = isolated_client.post(
        f"/api/v1/customer-portal/software/contracts/{draft_contract.id}/sign",
        json={"signer_name": "Portal Signer", "document_url": "https://example.com/signed.pdf", "consent_accepted": True},
        headers=p_headers,
    )
    assert r_draft.status_code == 409

    # Sent must succeed and move first milestone to Ready
    r_sent = isolated_client.post(
        f"/api/v1/customer-portal/software/contracts/{sent_contract.id}/sign",
        json={"signer_name": "Portal Signer", "document_url": "https://example.com/signed.pdf", "consent_accepted": True},
        headers=p_headers,
    )
    assert r_sent.status_code == 200
    db_session.refresh(ms)
    assert ms.status == "Ready"


def test_phase3_idempotent_automation_and_phase5_pdfs_and_routers(db_session, isolated_client):
    tenant, user, headers = _setup_software_tenant(db_session)
    acct = Account(id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, name="Auto Client Co", status="Active")
    db_session.add(acct)
    db_session.flush()

    contact = Contact(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        account_id=acct.id,
        full_name="Auto Client",
        email=f"auto-{uuid.uuid4().hex[:6]}@example.com",
        assigned_to=user.id,
    )
    db_session.add(contact)
    db_session.flush()

    req = SoftwareRequirement(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        account_id=acct.id,
        contact_id=contact.id,
        title="SaaS MVP Requirement",
        description="Build multi-tenant SaaS MVP",
        software_type="Web Application",
        currency="INR",
        priority="High",
        status="Approved",
    )
    db_session.add(req)
    db_session.flush()

    est = SoftwareEstimate(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        assigned_to=user.id,
        software_requirement_id=req.id,
        account_id=acct.id,
        contact_id=contact.id,
        estimate_number=f"EST-{uuid.uuid4().hex[:5]}",
        title="SaaS MVP",
        billing_type="Fixed Price",
        subtotal=Decimal("100000"),
        tax_amount=Decimal("18000"),
        total_amount=Decimal("118000"),
        status="Accepted",
    )
    db_session.add(est)
    db_session.flush()
    db_session.add(
        SoftwareEstimateItem(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            estimate_id=est.id,
            item_name="Backend API",
            quantity=1.0,
            unit_price=100000.0,
            line_subtotal=100000.0,
            line_discount=0.0,
            line_tax=0.0,
            line_total=100000.0,
            sort_order=1,
        )
    )
    db_session.commit()

    # Idempotent estimate -> draft contract
    c1 = on_software_estimate_accepted(db_session, tenant.id, est, actor_user_id=user.id)
    c2 = on_software_estimate_accepted(db_session, tenant.id, est, actor_user_id=user.id)
    assert c1 is not None and c2 is not None and c1.id == c2.id

    # Idempotent contract sign -> project
    c1.status = "Signed"
    p1 = on_software_contract_signed(db_session, tenant.id, c1, actor_user_id=user.id)
    p2 = on_software_contract_signed(db_session, tenant.id, c1, actor_user_id=user.id)
    assert p1 is not None and p2 is not None and p1.id == p2.id

    # Create a Sent SoftwareInvoice and verify both staff & portal PDF endpoints
    inv = SoftwareInvoice(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        project_id=p1.id,
        software_contract_id=c1.id,
        created_by=user.id,
        invoice_number=f"INV-{uuid.uuid4().hex[:5]}",
        currency="INR",
        issue_date=date.today(),
        status="Sent",
        subtotal=Decimal("50000.00"),
        tax_total=Decimal("9000.00"),
        total_amount=Decimal("59000.00"),
    )
    db_session.add(inv)
    db_session.flush()
    db_session.add(
        SoftwareInvoiceItem(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            invoice_id=inv.id,
            description="Phase 1 Milestone",
            quantity=Decimal("1.0000"),
            unit_price=Decimal("50000.00"),
            tax_percent=Decimal("18.00"),
            line_subtotal=Decimal("50000.00"),
            line_tax=Decimal("9000.00"),
            line_total=Decimal("59000.00"),
        )
    )
    p_user = CustomerPortalUser(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        account_id=acct.id,
        contact_id=contact.id,
        email=contact.email,
        password_hash=hash_password("Pass@12345"),
        status="Active",
    )
    db_session.add(p_user)
    db_session.commit()

    p_headers = {"Authorization": f"Bearer {make_access_token(p_user)}"}

    # Staff PDF endpoints
    r_pdf_est = isolated_client.get(f"/api/v1/software-estimates/{est.id}/pdf", headers=headers)
    assert r_pdf_est.status_code == 200
    assert r_pdf_est.headers["content-type"].startswith("application/pdf")
    assert r_pdf_est.content.startswith(b"%PDF")

    r_pdf_con = isolated_client.get(f"/api/v1/software-contracts/{c1.id}/pdf", headers=headers)
    assert r_pdf_con.status_code == 200
    assert r_pdf_con.content.startswith(b"%PDF")

    r_pdf_inv = isolated_client.get(f"/api/v1/software-invoices/{inv.id}/pdf", headers=headers)
    assert r_pdf_inv.status_code == 200
    assert r_pdf_inv.content.startswith(b"%PDF")

    # Portal Invoice PDF endpoint (ownership & status checked)
    r_portal_inv = isolated_client.get(f"/api/v1/customer-portal/software/invoices/{inv.id}/pdf", headers=p_headers)
    assert r_portal_inv.status_code == 200
    assert r_portal_inv.content.startswith(b"%PDF")

    # Re-enabled routers & software delivery report
    assert isolated_client.get("/api/v1/reports/summary", headers=headers).status_code == 200
    assert isolated_client.get("/api/v1/reports/software/pipeline", headers=headers).status_code == 200
    assert isolated_client.get("/api/v1/software-reports/team/time-summary", headers=headers).status_code == 200
    assert isolated_client.get("/api/v1/search/?q=Auto", headers=headers).status_code == 200
    assert isolated_client.get("/api/v1/import-export/leads/template", headers=headers).status_code == 200


def test_phase4_lead_and_contact_import_dedup_public_capture_and_sla(db_session, isolated_client):
    tenant, user, headers = _setup_software_tenant(db_session)

    # Public lead capture (honeypot ignored)
    r_spam = isolated_client.post(
        f"/api/v1/public/leads/{tenant.id}",
        json={"full_name": "Spam Bot", "email": "spam@example.com", "website_url": "http://spam.example"},
    )
    assert r_spam.status_code == 201
    assert db_session.query(Lead).filter(Lead.tenant_id == tenant.id, Lead.email == "spam@example.com").first() is None

    # Valid public capture
    pub_email = f"pub-{uuid.uuid4().hex[:6]}@example.com"
    r_pub = isolated_client.post(
        f"/api/v1/public/leads/{tenant.id}",
        json={"full_name": "Public Prospect", "email": pub_email, "phone": "+91 9876543210"},
    )
    assert r_pub.status_code == 201

    # Duplicate detection on staff lead create -> 409
    r_dup = isolated_client.post(
        "/api/v1/leads/",
        json={"full_name": "Dup Prospect", "email": pub_email.upper()},
        headers=headers,
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["detail"]["code"] == "DUPLICATE_LEAD"

    # CSV Lead import duplicate detection
    lead_csv = f"full_name,email,phone,source,status,notes\nDup CSV Lead,{pub_email},9876543210,Website,New,\n"
    r_imp_lead = isolated_client.post(
        "/api/v1/import-export/leads/import",
        files={"file": ("leads.csv", lead_csv.encode("utf-8"), "text/csv")},
        headers=headers,
    )
    assert r_imp_lead.status_code == 200
    assert r_imp_lead.json()["skipped_duplicates"] == 1
    assert r_imp_lead.json()["imported"] == 0

    # CSV Lead import with allow_duplicates=true
    r_imp_lead_allow = isolated_client.post(
        "/api/v1/import-export/leads/import?allow_duplicates=true",
        files={"file": ("leads.csv", lead_csv.encode("utf-8"), "text/csv")},
        headers=headers,
    )
    assert r_imp_lead_allow.status_code == 200
    assert r_imp_lead_allow.json()["imported"] == 1

    # CSV Contact import duplicate detection
    c_email = f"cdup-{uuid.uuid4().hex[:6]}@example.com"
    contact_csv = (
        f"full_name,email,phone\n"
        f"First Contact,{c_email},9988776655\n"
        f"Dup Contact,{c_email.upper()},+91 9988776655\n"
    )
    r_imp_con = isolated_client.post(
        "/api/v1/import-export/contacts/import",
        files={"file": ("contacts.csv", contact_csv.encode("utf-8"), "text/csv")},
        headers=headers,
    )
    assert r_imp_con.status_code == 200
    assert r_imp_con.json()["imported"] == 1
    assert r_imp_con.json()["skipped_duplicates"] == 1

    # Allow duplicate override + industry-aware conversion -> Deal + SoftwareRequirement
    r_ov = isolated_client.post(
        "/api/v1/leads/",
        json={"full_name": "Dup Allowed", "email": pub_email, "allow_duplicate": True},
        headers=headers,
    )
    assert r_ov.status_code == 201
    lead_id = r_ov.json()["id"]

    r_conv = isolated_client.post(
        f"/api/v1/leads/{lead_id}/convert",
        json={"create_deal": True, "create_software_requirement": True},
        headers=headers,
    )
    assert r_conv.status_code == 200
    body = r_conv.json()
    assert body["deal_created"] is True
    assert body["software_requirement_created"] is True
    deal = db_session.query(Deal).filter(Deal.id == uuid.UUID(body["deal_id"])).first()
    assert "Software Project Deal" in deal.name

    # Worker SLA alert on old uncontacted lead
    old_lead = Lead(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="Neglected Lead",
        status="New",
        assigned_to=user.id,
        created_at=datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=5),
    )
    db_session.add(old_lead)
    db_session.commit()
    sla_res = lead_first_response_alerts_job(db_session)
    assert sla_res["alerts_sent"] >= 1


def test_phase6_rate_limits_and_no_utcnow():
    root = Path(__file__).resolve().parents[1]
    for rel in (
        "app/routes/software_delivery_reports.py",
        "app/routes/import_export.py",
        "app/routes/import_export_extended.py",
        "app/routes/customer_portal_lifecycle.py",
        "app/routes/software_invoices.py",
        "app/routes/software_portal.py",
    ):
        txt = (root / rel).read_text(encoding="utf-8")
        assert "@limiter.limit(" in txt, f"Missing @limiter.limit in {rel}"

    for py_file in (root / "app").rglob("*.py"):
        assert "datetime.utcnow()" not in py_file.read_text(encoding="utf-8"), (
            f"Found deprecated datetime.utcnow() in {py_file}"
        )
