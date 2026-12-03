"""Final Step F1: Full End-to-End Software Services Lifecycle Test across Phases 1-7.

Flow:
  Lead -> Meeting logged -> Requirement -> Estimate with discount approval -> Accepted
  -> Monthly Retainer Contract -> Signed -> Project auto-created -> Time entries approved
  -> Period invoice generated with India GST split -> Recurring job creates next month's invoice
  -> Outgoing webhook delivered.

Prints what each step emails, notifies, or sends.
"""

import importlib
import pkgutil
import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core import dependencies as core_deps
from app.core import industry_modules as core_modules
from app.core import permissions as core_perms
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.account import Account
from app.models.activity import Activity
from app.models.activity_link import ActivityLink
from app.models.contact import Contact
from app.models.industry_pack import IndustryPack
from app.models.lead import Lead
from app.models.notification import Notification
from app.models.permission import Permission
from app.models.refresh_session import RefreshSession
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.software_contract import SoftwareContract
from app.models.software_growth_and_integrations import WebhookDelivery, WebhookEndpoint
from app.models.software_invoice import SoftwareInvoice
from app.models.software_project import SoftwareProject
from app.models.software_time_entry import SoftwareTimeEntry
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole
from app.services.email_service import SENT_EMAIL_OUTBOX
from app.services.gst_service import compute_gstin_checksum
from app.services.recurring_billing_service import software_recurring_billing_job
from app.services.webhook_service import deliver_pending_webhooks_job, encrypt_secret


@pytest.fixture()
def e2e_client(db_session):
    import app.routes as routes_pkg

    def _override_db():
        yield db_session

    overrides = {
        core_deps.get_db: _override_db,
        core_modules.get_db: _override_db,
        core_perms.get_db: _override_db,
    }
    for _imp, modname, _ispkg in pkgutil.iter_modules(routes_pkg.__path__):
        mod = importlib.import_module(f"app.routes.{modname}")
        if hasattr(mod, "get_db"):
            overrides[mod.get_db] = _override_db

    app.dependency_overrides.clear()
    app.dependency_overrides.update(overrides)
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()


def _make_gstin(state: str, pan: str) -> str:
    p = f"{state}{pan}1Z"
    return p + compute_gstin_checksum(p)


def _user_with_perms(db, tenant_id, name, role_name, perms):
    u = User(
        id=uuid.uuid4(), tenant_id=tenant_id, full_name=name,
        email=f"{name.lower().replace(' ', '')}-{uuid.uuid4().hex[:5]}@example.com",
        password=hash_password("Pass@12345"), status="Active",
    )
    db.add(u)
    db.flush()
    role = db.query(Role).filter(Role.name == role_name).first()
    if not role:
        role = Role(id=uuid.uuid4(), name=role_name)
        db.add(role)
        db.flush()
    db.add(UserRole(user_id=u.id, role_id=role.id))
    for pname in perms:
        perm = db.query(Permission).filter(Permission.name == pname).first()
        if not perm:
            perm = Permission(id=uuid.uuid4(), name=pname, description=pname)
            db.add(perm)
            db.flush()
        if not db.query(RolePermission).filter(RolePermission.role_id == role.id, RolePermission.permission_id == perm.id).first():
            db.add(RolePermission(role_id=role.id, permission_id=perm.id))
    sid = uuid.uuid4()
    db.add(
        RefreshSession(
            family_id=sid, user_id=u.id, tenant_id=tenant_id,
            token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=2), revoked=False,
        )
    )
    db.flush()
    hdr = {
        "Authorization": f"Bearer {create_access_token({'user_id': str(u.id), 'tenant_id': str(tenant_id), 'email': u.email, 'mfa_verified': True, 'token_type': 'access', 'sid': str(sid)})}"
    }
    return u, hdr


def test_final_e2e_software_services_phases_1_to_7(db_session, e2e_client):
    SENT_EMAIL_OUTBOX.clear()
    tenant = Tenant(id=uuid.uuid4(), name="SCuilONE E2E SoftTech", industry="Software Services", status="Active")
    db_session.add(tenant)
    db_session.flush()

    pack = db_session.query(IndustryPack).filter(IndustryPack.pack_key == "software").first()
    if not pack:
        pack = IndustryPack(
            id=uuid.uuid4(), pack_key="software", name="Software Services", description="Pack",
            version="1.0.0", is_active=True,
            default_config={
                "enabled_modules": [
                    "leads", "contacts", "accounts", "deals", "activities",
                    "software_requirements", "software_estimates", "software_contracts",
                    "software_projects", "software_invoices", "software_time_entries",
                ]
            },
        )
        db_session.add(pack)
        db_session.flush()

    db_session.add(
        TenantIndustryConfig(
            id=uuid.uuid4(), tenant_id=tenant.id, industry_pack_id=pack.id,
            overrides={
                "enabled_modules": pack.default_config["enabled_modules"],
                "settings": {
                    "auto_create_project_on_contract_sign": True,
                    "auto_send_recurring_invoices": True,
                    "discount_approval_rules": [
                        {"max_percent": 10, "approver_permission": None},
                        {"max_percent": 100, "approver_permission": "software_estimates.approve_discount_manager"},
                    ],
                },
            },
        )
    )

    rep, rep_hdr = _user_with_perms(db_session, tenant.id, "E2E Rep", "E2E Rep Role", [
        "industry_config.update", "lead.create", "lead.view", "activity.create", "activity.view", "activity.update",
        "software_requirement.create", "software_requirement.view",
        "software_estimate.create", "software_estimate.view", "software_estimate.update",
        "software_contract.create", "software_contract.view", "software_contract.update",
        "software_project.view", "software_invoice.create", "software_invoice.view", "software_invoice.send",
    ])
    mgr, mgr_hdr = _user_with_perms(db_session, tenant.id, "E2E Manager", "E2E Mgr Role", [
        "software_estimate.view", "software_estimates.approve_discount_manager",
    ])

    # Configure GST profile (Telangana 36) & Outgoing Webhook
    assert e2e_client.put(
        "/api/v1/software-tax/profile",
        json={
            "legal_name": "SCuilONE E2E SoftTech Pvt Ltd",
            "gstin": _make_gstin("36", "AABCS1234A"),
            "state_code": "36",
            "default_sac_code": "998314",
            "default_gst_rate": "18.00",
        },
        headers=rep_hdr,
    ).status_code == 200

    wh_ep = WebhookEndpoint(
        id=uuid.uuid4(), tenant_id=tenant.id, name="E2E Webhook", channel_type="generic",
        url="https://hooks.example.com/e2e", secret_encrypted=encrypt_secret("whsec_e2e_secret"),
        subscribed_events=["invoice.sent", "invoice.paid"], is_active=True, created_by=rep.id,
    )
    db_session.add(wh_ep)
    db_session.commit()

    # 1. Lead + Meeting logged -> sets first_contacted_at
    lead = Lead(id=uuid.uuid4(), tenant_id=tenant.id, full_name="E2E Prospect", email="e2e@example.com", status="New", assigned_to=rep.id)
    acct = Account(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=rep.id, name="E2E Hyd Client",
        status="Active", gstin=_make_gstin("36", "BBBCD5678E"), billing_state_code="36",
    )
    db_session.add_all([lead, acct])
    db_session.flush()
    contact = Contact(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=rep.id, account_id=acct.id,
        full_name="E2E Buyer", email="buyer.e2e@example.com",
    )
    db_session.add(contact)
    db_session.commit()

    r_call = e2e_client.post(
        "/api/v1/software-meetings/quick-call",
        json={"subject": "Discovery Call", "outcome": "Qualified", "actual_duration_minutes": 30, "lead_id": str(lead.id)},
        headers=rep_hdr,
    )
    assert r_call.status_code == 201
    print("[Step 1] Lead created & Discovery Call logged -> lead.first_contacted_at set")

    # 2. Requirement -> Estimate (Monthly Retainer, 15% discount -> requires manager approval)
    r_req = e2e_client.post(
        "/api/v1/software-requirements/",
        json={
            "account_id": str(acct.id), "contact_id": str(contact.id),
            "title": "Retainer Platform", "description": "Monthly engineering retainer",
            "software_type": "Web Application", "currency": "INR", "priority": "High",
        },
        headers=rep_hdr,
    )
    assert r_req.status_code == 201, r_req.text
    req_id = r_req.json()["id"]

    r_est = e2e_client.post(
        "/api/v1/software-estimates/",
        json={
            "software_requirement_id": req_id,
            "title": "Monthly Retainer Proposal",
            "billing_type": "Monthly Retainer",
            "retainer_amount": "50000.00",
            "included_hours": "10.00",
            "overage_hourly_rate": "1000.00",
            "billing_cycle": "Monthly",
            "unused_hours_policy": "Carry Forward",
            "discount_amount": "15000.00",
            "items": [{"item_name": "Retainer Setup", "quantity": "1", "unit_price": "100000.00"}],
        },
        headers=rep_hdr,
    )
    assert r_est.status_code == 201, r_est.text
    est_id = r_est.json()["id"]

    # Blocked from sending before discount approval
    assert e2e_client.put(f"/api/v1/software-estimates/{est_id}", json={"status": "Sent", "expiry_date": "2027-12-31"}, headers=rep_hdr).status_code == 409
    app_id = e2e_client.post(f"/api/v1/software-estimates/{est_id}/discount-approvals/request", headers=rep_hdr).json()["id"]
    assert e2e_client.post(f"/api/v1/software-estimates/{est_id}/discount-approvals/{app_id}/approve", headers=mgr_hdr).status_code == 200
    assert e2e_client.put(f"/api/v1/software-estimates/{est_id}", json={"status": "Sent", "expiry_date": "2027-12-31"}, headers=rep_hdr).status_code == 200
    assert e2e_client.put(f"/api/v1/software-estimates/{est_id}", json={"status": "Accepted"}, headers=rep_hdr).status_code == 200
    print("[Step 2] Estimate discount approved by manager -> Sent -> Accepted (notifications sent)")

    # 3. Monthly Retainer Contract -> Signed -> Project auto-created
    r_con = e2e_client.post(
        "/api/v1/software-contracts/",
        json={"software_estimate_id": est_id, "scope_of_work": "Engineering", "deliverables": "Monthly releases"},
        headers=rep_hdr,
    )
    assert r_con.status_code == 201, r_con.text
    con_id = r_con.json()["id"]
    assert e2e_client.patch(f"/api/v1/software-contracts/{con_id}", json={"status": "Sent"}, headers=rep_hdr).status_code == 200
    assert e2e_client.patch(f"/api/v1/software-contracts/{con_id}", json={"status": "Signed"}, headers=rep_hdr).status_code == 200

    proj = db_session.query(SoftwareProject).filter(SoftwareProject.software_contract_id == uuid.UUID(con_id)).first()
    assert proj is not None
    print(f"[Step 3] Retainer Contract signed -> Project {proj.project_number} auto-created")

    # 4. Approved time entry (12 hrs -> 2 hrs overage) -> Generate Jan invoice with 18% CGST+SGST split -> Send
    task = Activity(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=rep.id, assigned_to=rep.id,
        title="API Sprint", activity_type="Task", status="In Progress", priority="High",
    )
    db_session.add(task)
    db_session.flush()
    db_session.add(ActivityLink(tenant_id=tenant.id, activity_id=task.id, module="software_project", record_id=proj.id))
    te = SoftwareTimeEntry(
        id=uuid.uuid4(), tenant_id=tenant.id, activity_id=task.id, user_id=rep.id,
        duration_minutes=720, work_date=date(2026, 1, 15), is_billable=True, billing_status="Approved", source="manual",
    )
    db_session.add(te)
    db_session.commit()

    r_inv = e2e_client.post(
        "/api/v1/software-invoices/generate-from-time",
        json={"project_id": str(proj.id), "period_start": "2026-01-01", "period_end": "2026-01-31", "tax_percent": "18.00"},
        headers=rep_hdr,
    )
    assert r_inv.status_code == 201, r_inv.text
    inv = r_inv.json()
    assert inv["tax_regime"] == "CGST_SGST"
    assert Decimal(str(inv["subtotal"])) == Decimal("52000.00")
    assert Decimal(str(inv["cgst_amount"])) == Decimal("4680.00")
    assert Decimal(str(inv["sgst_amount"])) == Decimal("4680.00")

    assert e2e_client.patch(f"/api/v1/software-invoices/{inv['id']}/status", json={"status": "Sent"}, headers=rep_hdr).status_code == 200
    print(f"[Step 4] Period invoice {inv['invoice_number']} generated (CGST 4680 + SGST 4680) & Sent")

    # 5. Recurring billing job creates Feb invoice automatically
    con_row = db_session.query(SoftwareContract).filter(SoftwareContract.id == uuid.UUID(con_id)).first()
    con_row.next_invoice_date = date(2026, 2, 1)
    db_session.commit()
    rec_res = software_recurring_billing_job(db_session, today=date(2026, 2, 1), dry_run=False)
    assert rec_res["retainer_invoices_created"] == 1
    assert db_session.query(SoftwareInvoice).filter(SoftwareInvoice.tenant_id == tenant.id).count() == 2
    print(f"[Step 5] Recurring job created Feb invoice: {rec_res}")

    # 6. Deliver outgoing webhook
    delivered_events = []
    wh_res = deliver_pending_webhooks_job(
        db_session,
        sender=lambda url, body, hdrs: (delivered_events.append((url, hdrs["X-SCuilONE-Event"], hdrs["X-SCuilONE-Event-ID"])), (200, "ok"))[1],
    )
    assert wh_res["delivered"] >= 1
    notif_count = db_session.query(Notification).filter(Notification.tenant_id == tenant.id).count()
    print(f"[Step 6] Webhooks delivered: {delivered_events} | In-app notifications: {notif_count} | Emails queued: {len(SENT_EMAIL_OUTBOX)}")
