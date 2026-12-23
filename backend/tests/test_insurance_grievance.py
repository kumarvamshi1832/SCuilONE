"""Tests for cross-vertical Insurance Grievance & Customer Appeals module."""
from __future__ import annotations

import uuid
from datetime import date, timedelta

from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.account import Account
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.industry_pack import IndustryPack
from app.models.insurance import InsCustomer
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole


def _setup_world(db_session):
    seed_roles_data(db_session)
    seed_permissions_data(db_session)
    seed_role_permissions_data(db_session)

    pack = db_session.query(IndustryPack).filter(IndustryPack.pack_key == "insurance_agencies").first()
    if not pack:
        pack = IndustryPack(
            id=uuid.uuid4(),
            pack_key="insurance_agencies",
            name="Insurance Agencies",
            description="Insurance Pack",
            version="1.0.0",
            is_active=True,
            default_config={"enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]},
        )
        db_session.add(pack)
        db_session.flush()

    owner_role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    slug = uuid.uuid4().hex[:6]

    t1 = Tenant(id=uuid.uuid4(), name=f"GrvT1 {slug}", industry="insurance_agencies", business_type=None, status="Active")
    t2 = Tenant(id=uuid.uuid4(), name=f"GrvT2 {slug}", industry="insurance_agencies", business_type=None, status="Active")
    db_session.add_all([t1, t2])
    db_session.flush()
    for t in (t1, t2):
        db_session.add(
            TenantIndustryConfig(
                id=uuid.uuid4(),
                tenant_id=t.id,
                industry_pack_id=pack.id,
                overrides={"enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]},
            )
        )

    admin1 = User(id=uuid.uuid4(), tenant_id=t1.id, full_name="Admin1", email=f"adm1_{slug}@grv.local", password="h", status="Active")
    officer = User(id=uuid.uuid4(), tenant_id=t1.id, full_name="Officer", email=f"off_{slug}@grv.local", password="h", status="Active")
    admin2 = User(id=uuid.uuid4(), tenant_id=t2.id, full_name="Admin2", email=f"adm2_{slug}@grv.local", password="h", status="Active")
    db_session.add_all([admin1, officer, admin2])
    db_session.flush()
    db_session.add_all([
        UserRole(user_id=admin1.id, role_id=owner_role.id),
        UserRole(user_id=officer.id, role_id=owner_role.id),
        UserRole(user_id=admin2.id, role_id=owner_role.id),
    ])

    acct = Account(id=uuid.uuid4(), tenant_id=t1.id, name="GrvAcct", created_by=admin1.id)
    db_session.add(acct)
    db_session.flush()
    c1 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, full_name="Alice", email=f"a_{slug}@grv.local", created_by=admin1.id)
    c2 = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, full_name="Bob", email=f"b_{slug}@grv.local", created_by=admin1.id)
    db_session.add_all([c1, c2])
    db_session.flush()
    pu1 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, contact_id=c1.id, email=c1.email, password_hash="h", status="Active")
    pu2 = CustomerPortalUser(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, contact_id=c2.id, email=c2.email, password_hash="h", status="Active")
    cust1 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c1.id, account_id=acct.id, full_name="Alice", phone=f"97711{uuid.uuid4().hex[:5]}", email=c1.email)
    cust2 = InsCustomer(id=uuid.uuid4(), tenant_id=t1.id, contact_id=c2.id, account_id=acct.id, full_name="Bob", phone=f"97712{uuid.uuid4().hex[:5]}", email=c2.email)
    db_session.add_all([pu1, pu2, cust1, cust2])
    db_session.commit()

    return {
        "admin1_ctx": {"user_id": str(admin1.id), "tenant_id": str(t1.id), "role": "Tenant Owner", "email": admin1.email},
        "admin2_ctx": {"user_id": str(admin2.id), "tenant_id": str(t2.id), "role": "Tenant Owner", "email": admin2.email},
        "pu1_ctx": {"portal_user_id": pu1.id, "tenant_id": t1.id, "account_id": acct.id, "contact_id": c1.id, "email": pu1.email, "linked": {}},
        "pu2_ctx": {"portal_user_id": pu2.id, "tenant_id": t1.id, "account_id": acct.id, "contact_id": c2.id, "email": pu2.email, "linked": {}},
        "officer": officer,
        "owner_role": owner_role,
    }


def test_grievance_rbac_lifecycle_and_isolation(db_session, api_client_factory, monkeypatch):
    from app.services import insurance_grievance_service as svc

    sent_emails: list[tuple[str, str, str]] = []

    def _fake_email(to_email, subject, body):
        sent_emails.append((to_email, subject, body))
        raise RuntimeError("SMTP down")  # verify error is swallowed safely

    monkeypatch.setattr(svc, "send_notification_email", _fake_email)

    w = _setup_world(db_session)

    # RBAC permissions seeded and granted to Tenant Owner
    expected = {"ins_grievance.view", "ins_grievance.create", "ins_grievance.update", "ins_grievance.resolve"}
    perms = db_session.query(Permission).filter(Permission.name.in_(expected)).all()
    assert {p.name for p in perms} == expected
    granted = (
        db_session.query(RolePermission)
        .filter(
            RolePermission.role_id == w["owner_role"].id,
            RolePermission.permission_id.in_([p.id for p in perms]),
        )
        .count()
    )
    assert granted == 4

    staff1 = api_client_factory(staff_ctx=w["admin1_ctx"])
    staff2 = api_client_factory(staff_ctx=w["admin2_ctx"])
    p1 = api_client_factory(portal_ctx=w["pu1_ctx"])
    p2 = api_client_factory(portal_ctx=w["pu2_ctx"])

    # 1. Portal creates grievance (default 15-day SLA)
    r = p1.post(
        "/api/v1/customer-portal/insurance/grievances",
        json={
            "vertical": "travel",
            "category": "claim_settlement_delay",
            "description": "My travel medical claim has not been settled after 10 days.",
        },
    )
    assert r.status_code == 201, r.text
    grv = r.json()
    assert grv["complaint_number"].startswith("GRV-")
    assert grv["source"] == "portal"
    assert grv["status"] == "submitted"
    assert grv["escalation_level"] == 0
    assert grv["target_resolution_date"] == (date.today() + timedelta(days=15)).isoformat()
    gid = grv["id"]

    # Cross-customer & cross-tenant 404 isolation
    assert p2.get(f"/api/v1/customer-portal/insurance/grievances/{gid}").status_code == 404
    assert staff2.get(f"/api/v1/insurance/grievances/{gid}").status_code == 404

    # 2. Acknowledge (triggers email, SMTP error swallowed)
    r = staff1.post(
        f"/api/v1/insurance/grievances/{gid}/transition",
        json={"status": "acknowledged"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "acknowledged"

    # 3. Assign officer
    r = staff1.post(
        f"/api/v1/insurance/grievances/{gid}/assign",
        json={"assigned_officer_id": str(w["officer"].id)},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "assigned"
    assert r.json()["assigned_officer_id"] == str(w["officer"].id)

    # 4. Escalate without reason -> 422; with reason -> bumps escalation_level
    assert staff1.post(f"/api/v1/insurance/grievances/{gid}/transition", json={"status": "escalated"}).status_code == 422
    r = staff1.post(
        f"/api/v1/insurance/grievances/{gid}/transition",
        json={"status": "escalated", "escalation_reason": "Approaching SLA deadline"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "escalated"
    assert r.json()["escalation_level"] == 1
    assert r.json()["escalation_reason"] == "Approaching SLA deadline"

    # 5. Resolve without resolution_notes -> 422; with notes -> resolved + timestamp
    assert staff1.post(f"/api/v1/insurance/grievances/{gid}/resolve", json={"decision": "resolved"}).status_code == 422
    r = staff1.post(
        f"/api/v1/insurance/grievances/{gid}/resolve",
        json={"decision": "resolved", "resolution_notes": "Claim settled via UTR-GRV-01."},
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "resolved"
    assert r.json()["resolved_at"] is not None

    # 6. Close grievance
    r = staff1.post(f"/api/v1/insurance/grievances/{gid}/close")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "closed"
    assert r.json()["closed_at"] is not None

    # List filtered by vertical & status
    lst = staff1.get("/api/v1/insurance/grievances?vertical=travel&status=closed").json()
    assert lst["total"] == 1
    assert lst["items"][0]["id"] == gid

    # Portal sees own grievance
    assert p1.get(f"/api/v1/customer-portal/insurance/grievances/{gid}").status_code == 200

    # Emails attempted on acknowledge, escalate, resolve
    assert len(sent_emails) == 3
