"""Phase 5 tests: Software meetings & calls, first_contacted_at, follow-up tasks,
reminder job idempotency, customer portal visibility, and tenant isolation.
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
from app.core.timeutils import utcnow_naive
from app.main import app
from app.models.account import Account
from app.models.activity import Activity
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.lead import Lead
from app.models.permission import Permission
from app.models.refresh_session import RefreshSession
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.software_contract import SoftwareContract
from app.models.software_estimate import SoftwareEstimate
from app.models.software_project import SoftwareProject
from app.models.software_requirement import SoftwareRequirement
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole
from app.routes.customer_portal import make_access_token
from app.worker.jobs import software_meeting_reminders_job


@pytest.fixture()
def mtg_client(db_session):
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


def _seed_tenant_user(db, name: str):
    tenant = Tenant(id=uuid.uuid4(), name=name, industry="Software Services", status="Active")
    db.add(tenant)
    db.flush()
    user = User(
        id=uuid.uuid4(), tenant_id=tenant.id, full_name=f"{name} User",
        email=f"u-{uuid.uuid4().hex[:6]}@example.com", password=hash_password("Pass@12345"), status="Active",
    )
    db.add(user)
    db.flush()
    role = db.query(Role).filter(Role.name == "Tenant Owner").first()
    if not role:
        role = Role(id=uuid.uuid4(), name="Tenant Owner")
        db.add(role)
        db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))
    for pname in ("activity.create", "activity.view", "activity.update", "lead.view"):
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
            family_id=sid, user_id=user.id, tenant_id=tenant.id,
            token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=2), revoked=False,
        )
    )
    db.commit()
    hdr = {
        "Authorization": f"Bearer {create_access_token({'user_id': str(user.id), 'tenant_id': str(tenant.id), 'email': user.email, 'mfa_verified': True, 'token_type': 'access', 'sid': str(sid)})}"
    }
    return tenant, user, hdr


def test_meetings_lifecycle_first_contacted_followup_reminders_portal_and_isolation(db_session, mtg_client):
    t1, u1, h1 = _seed_tenant_user(db_session, "Tenant One")
    t2, _u2, h2 = _seed_tenant_user(db_session, "Tenant Two")

    lead = Lead(id=uuid.uuid4(), tenant_id=t1.id, full_name="Prospect A", status="New", assigned_to=u1.id)
    acct = Account(id=uuid.uuid4(), tenant_id=t1.id, created_by=u1.id, name="Portal Co", status="Active")
    db_session.add_all([lead, acct])
    db_session.flush()
    contact = Contact(
        id=uuid.uuid4(), tenant_id=t1.id, created_by=u1.id, account_id=acct.id,
        full_name="Portal Buyer", email=f"pb-{uuid.uuid4().hex[:5]}@example.com",
    )
    db_session.add(contact)
    db_session.flush()
    req = SoftwareRequirement(
        id=uuid.uuid4(), tenant_id=t1.id, created_by=u1.id, account_id=acct.id, contact_id=contact.id,
        title="Req", description="Desc", software_type="Web Application", currency="INR", priority="High", status="Approved",
    )
    db_session.add(req)
    db_session.flush()
    est = SoftwareEstimate(
        id=uuid.uuid4(), tenant_id=t1.id, created_by=u1.id, assigned_to=u1.id,
        software_requirement_id=req.id, account_id=acct.id, contact_id=contact.id,
        estimate_number=f"EST-{uuid.uuid4().hex[:5]}", title="Est", billing_type="Fixed Price",
        subtotal=Decimal("10000"), tax_amount=Decimal("0"), total_amount=Decimal("10000"), status="Accepted",
    )
    db_session.add(est)
    db_session.flush()
    con = SoftwareContract(
        id=uuid.uuid4(), tenant_id=t1.id, created_by=u1.id, assigned_to=u1.id,
        software_estimate_id=est.id, account_id=acct.id, contact_id=contact.id,
        contract_number=f"CON-{uuid.uuid4().hex[:5]}", title="Con", billing_type="Fixed Price",
        contract_value=Decimal("10000"), currency="INR", status="Signed",
        scope_of_work="Scope", deliverables="Deliverables",
    )
    db_session.add(con)
    db_session.flush()
    proj = SoftwareProject(
        id=uuid.uuid4(), tenant_id=t1.id, created_by=u1.id, software_contract_id=con.id,
        project_manager_id=u1.id, project_number=f"PRJ-{uuid.uuid4().hex[:5]}", name="Proj",
        scope_of_work="Scope", deliverables="Deliverables", status="Active",
        priority="High", budget=Decimal("10000"), currency="INR", start_date=date.today(),
    )
    p_user = CustomerPortalUser(
        id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, contact_id=contact.id,
        email=contact.email, password_hash=hash_password("Pass@12345"), status="Active",
    )
    db_session.add_all([proj, p_user])
    db_session.commit()

    now = utcnow_naive()
    # 1. Schedule a customer-visible Demo in 15 minutes + a hidden internal meeting
    r_vis = mtg_client.post(
        "/api/v1/software-meetings/",
        json={
            "meeting_type": "Demo",
            "subject": "Architecture Demo",
            "scheduled_start": (now + timedelta(minutes=15)).isoformat(),
            "visible_to_customer": True,
            "lead_id": str(lead.id),
            "project_id": str(proj.id),
            "attendees": [{"attendee_type": "internal_user", "user_id": str(u1.id)}],
        },
        headers=h1,
    )
    assert r_vis.status_code == 201, r_vis.text
    m_vis_id = r_vis.json()["id"]

    r_priv = mtg_client.post(
        "/api/v1/software-meetings/",
        json={
            "meeting_type": "Meeting",
            "subject": "Internal Pricing Sync",
            "scheduled_start": (now + timedelta(hours=3)).isoformat(),
            "visible_to_customer": False,
            "project_id": str(proj.id),
        },
        headers=h1,
    )
    assert r_priv.status_code == 201
    m_priv_id = r_priv.json()["id"]

    # 2. Reminder job is idempotent (first run sends 1, second run sends 0)
    rem1 = software_meeting_reminders_job(db_session, now=now, lead_minutes=30)
    rem2 = software_meeting_reminders_job(db_session, now=now, lead_minutes=30)
    assert rem1["reminded"] == 1
    assert rem2["reminded"] == 0

    # 3. Portal sees ONLY visible_to_customer meeting
    p_hdr = {"Authorization": f"Bearer {make_access_token(p_user)}"}
    r_pm = mtg_client.get(f"/api/v1/customer-portal/software/projects/{proj.id}/meetings", headers=p_hdr)
    assert r_pm.status_code == 200
    assert [it["subject"] for it in r_pm.json()["items"]] == ["Architecture Demo"]

    # 4. Complete meeting -> sets lead.first_contacted_at and creates follow-up task
    r_comp = mtg_client.post(
        f"/api/v1/software-meetings/{m_vis_id}/complete",
        json={
            "outcome": "Interested",
            "actual_duration_minutes": 45,
            "notes": "Great demo",
            "next_step": "Send proposal",
            "create_follow_up_task": True,
        },
        headers=h1,
    )
    assert r_comp.status_code == 200, r_comp.text
    assert r_comp.json()["follow_up_task_id"] is not None
    db_session.refresh(lead)
    assert lead.first_contacted_at is not None
    assert db_session.query(Activity).filter(Activity.id == uuid.UUID(r_comp.json()["follow_up_task_id"])).first() is not None

    # 5. Cancel internal meeting
    assert mtg_client.post(f"/api/v1/software-meetings/{m_priv_id}/cancel", headers=h1).status_code == 200

    # 6. Tenant isolation: Tenant 2 sees 0 meetings and gets 404 on Tenant 1's meeting
    assert mtg_client.get("/api/v1/software-meetings/", headers=h2).json()["items"] == []
    assert mtg_client.post(f"/api/v1/software-meetings/{m_vis_id}/cancel", headers=h2).status_code == 404


def test_meeting_links_must_belong_to_the_callers_tenant(db_session, mtg_client):
    t1, u1, h1 = _seed_tenant_user(db_session, "Link Tenant One")
    _t2, u2, h2 = _seed_tenant_user(db_session, "Link Tenant Two")

    lead = Lead(id=uuid.uuid4(), tenant_id=t1.id, full_name="Private Prospect", status="New", assigned_to=u1.id)
    acct = Account(id=uuid.uuid4(), tenant_id=t1.id, created_by=u1.id, name="Private Co", status="Active")
    db_session.add_all([lead, acct])
    db_session.flush()
    contact = Contact(id=uuid.uuid4(), tenant_id=t1.id, account_id=acct.id, created_by=u1.id, full_name="Private Contact")
    db_session.add(contact)
    db_session.commit()

    start = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    base = {"subject": "Cross tenant", "scheduled_start": start}
    foreign = [
        {"owner_id": str(u1.id)},
        {"lead_id": str(lead.id)},
        {"account_id": str(acct.id)},
        {"contact_id": str(contact.id)},
        {"deal_id": str(uuid.uuid4())},
        {"software_requirement_id": str(uuid.uuid4())},
        {"project_id": str(uuid.uuid4())},
        {"contract_id": str(uuid.uuid4())},
        {"attendees": [{"attendee_type": "internal_user", "user_id": str(u1.id)}]},
        {"attendees": [{"attendee_type": "external_contact", "contact_id": str(contact.id)}]},
    ]
    for extra in foreign:
        r = mtg_client.post("/api/v1/software-meetings/", json={**base, **extra}, headers=h2)
        assert r.status_code == 404, (extra, r.status_code, r.text)

    r = mtg_client.post(
        "/api/v1/software-meetings/quick-call",
        json={"subject": "Cross tenant call", "outcome": "Interested", "lead_id": str(lead.id)},
        headers=h2,
    )
    assert r.status_code == 404, r.text
    assert mtg_client.get("/api/v1/software-meetings/", headers=h2).json()["items"] == []
    db_session.refresh(lead)
    assert lead.first_contacted_at is None

    own = mtg_client.post("/api/v1/software-meetings/", json=base, headers=h2)
    assert own.status_code == 201, own.text
    own_id = own.json()["id"]
    r = mtg_client.patch(f"/api/v1/software-meetings/{own_id}", json={"owner_id": str(u1.id)}, headers=h2)
    assert r.status_code == 404, r.text
    assert mtg_client.get("/api/v1/software-meetings/", headers=h2).json()["items"][0]["owner_id"] == str(u2.id)

    # Links inside the tenant still work, on create and on update.
    ok = mtg_client.post(
        "/api/v1/software-meetings/",
        json={
            **base,
            "owner_id": str(u1.id),
            "lead_id": str(lead.id),
            "account_id": str(acct.id),
            "contact_id": str(contact.id),
            "attendees": [{"attendee_type": "external_contact", "contact_id": str(contact.id)}],
        },
        headers=h1,
    )
    assert ok.status_code == 201, ok.text
    r = mtg_client.patch(f"/api/v1/software-meetings/{ok.json()['id']}", json={"owner_id": str(u1.id)}, headers=h1)
    assert r.status_code == 200, r.text


def test_completed_meeting_cannot_be_cancelled(db_session, mtg_client):
    _t, _u, headers = _seed_tenant_user(db_session, "Cancel Tenant")
    call = mtg_client.post(
        "/api/v1/software-meetings/quick-call",
        json={"subject": "Finished call", "outcome": "Interested"},
        headers=headers,
    )
    assert call.status_code == 201, call.text

    r = mtg_client.post(f"/api/v1/software-meetings/{call.json()['id']}/cancel", headers=headers)
    assert r.status_code == 409, r.text
    item = mtg_client.get("/api/v1/software-meetings/", headers=headers).json()["items"][0]
    assert item["status"] == "Completed"
    assert item["outcome"] == "Interested"
