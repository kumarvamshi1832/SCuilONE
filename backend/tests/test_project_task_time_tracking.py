"""Tests for direct timer & manual time tracking on SoftwareProjectTask -> generate-from-time."""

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
from app.models.activity import Activity
from app.models.activity_link import ActivityLink
from app.models.industry_pack import IndustryPack
from app.models.permission import Permission
from app.models.refresh_session import RefreshSession
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.software_contract import SoftwareContract
from app.models.software_crm_lifecycle import SoftwareProjectTask
from app.models.software_estimate import SoftwareEstimate
from app.models.software_project import SoftwareProject
from app.models.software_requirement import SoftwareRequirement
from app.models.software_time_entry import SoftwareTimeEntry
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole


@pytest.fixture(scope="function")
def pt_client(db_session):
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

    prev = dict(app.dependency_overrides)
    app.dependency_overrides.clear()
    app.dependency_overrides.update(overrides)
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)


def test_timer_and_manual_time_on_project_task_updates_actual_hours_and_bills_tm(pt_client, db_session):
    pack = db_session.query(IndustryPack).filter(IndustryPack.pack_key == "software").first()
    if not pack:
        pack = IndustryPack(
            id=uuid.uuid4(),
            pack_key="software",
            name="Software Services",
            version="1.0.0",
            is_active=True,
            default_config={
                "enabled_modules": [
                    "software_requirements",
                    "software_estimates",
                    "software_contracts",
                    "software_projects",
                    "software_time_entries",
                    "software_invoices",
                    "activities",
                ]
            },
        )
        db_session.add(pack)

    tenant = Tenant(id=uuid.uuid4(), name="TaskTimer Labs", industry="software", status="Active")
    role = Role(id=uuid.uuid4(), name=f"Owner_{uuid.uuid4().hex[:6]}")
    db_session.add_all([tenant, role])
    db_session.flush()

    perm_names = [
        "activity.view",
        "activity.update",
        "activity.delete",
        "software_contract.update",
        "software_project.view",
        "software_project.update",
        "software_invoice.view",
        "software_invoice.create",
    ]
    for pname in perm_names:
        perm = db_session.query(Permission).filter(Permission.name == pname).first()
        if not perm:
            perm = Permission(id=uuid.uuid4(), name=pname, description=pname)
            db_session.add(perm)
            db_session.flush()
        db_session.add(RolePermission(role_id=role.id, permission_id=perm.id))

    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="Dev One",
        email=f"dev.{uuid.uuid4().hex[:6]}@example.com",
        password=hash_password("Pass@12345"),
        status="Active",
        must_change_password=False,
        profile_completed=True,
    )
    db_session.add(user)
    db_session.flush()
    db_session.add(UserRole(user_id=user.id, role_id=role.id))

    req = SoftwareRequirement(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        title="Mobile App Refactor",
        description="Hourly T&M",
        software_type="Mobile Application",
        currency="INR",
        status="Qualified",
    )
    db_session.add(req)
    db_session.flush()

    est = SoftwareEstimate(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        software_requirement_id=req.id,
        estimate_number=f"EST-{uuid.uuid4().hex[:6]}",
        title="T&M Estimate",
        currency="INR",
        billing_type="Time & Material",
        hourly_rate=Decimal("2500.00"),
        issue_date=date.today(),
        expiry_date=date.today() + timedelta(days=30),
        subtotal=Decimal("0.00"),
        discount_amount=Decimal("0.00"),
        tax_amount=Decimal("0.00"),
        total_amount=Decimal("0.00"),
        status="Accepted",
    )
    db_session.add(est)
    db_session.flush()

    contract = SoftwareContract(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        software_estimate_id=est.id,
        contract_number=f"CON-{uuid.uuid4().hex[:6]}",
        title="T&M Contract",
        scope_of_work="Hourly dev",
        deliverables="Code",
        currency="INR",
        billing_type="Time & Material",
        hourly_rate=Decimal("2500.00"),
        contract_value=Decimal("0.00"),
        issue_date=date.today(),
        status="Signed",
    )
    db_session.add(contract)
    db_session.flush()

    project = SoftwareProject(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        software_contract_id=contract.id,
        project_number=f"PRJ-{uuid.uuid4().hex[:6]}",
        name="Mobile App",
        scope_of_work="Hourly dev",
        deliverables="Code",
        currency="INR",
        budget=Decimal("0.00"),
        status="Active",
    )
    db_session.add(project)
    db_session.flush()

    task = SoftwareProjectTask(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        project_id=project.id,
        title="[APP-101] Refactor Auth Screen",
        status="In Progress",
        priority="High",
        estimated_hours=Decimal("4.00"),
        created_by=user.id,
    )
    db_session.add(task)

    sid = uuid.uuid4()
    db_session.add(
        RefreshSession(
            family_id=sid,
            user_id=user.id,
            tenant_id=tenant.id,
            token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
            revoked=False,
        )
    )
    db_session.commit()

    tok = create_access_token(
        {
            "user_id": str(user.id),
            "tenant_id": str(tenant.id),
            "role": role.name,
            "mfa_verified": True,
            "token_type": "access",
            "sid": str(sid),
        }
    )
    hdr = {"Authorization": f"Bearer {tok}"}

    # 1. Start & stop timer directly on project_task_id
    r_start = pt_client.post(
        "/api/v1/software-time-entries/timer/start",
        json={"project_task_id": str(task.id), "is_billable": True, "notes": "Working on auth"},
        headers=hdr,
    )
    assert r_start.status_code == 201, r_start.text
    timer_id = r_start.json()["id"]
    assert r_start.json()["project_task_id"] == str(task.id)
    assert r_start.json()["activity_id"] is None

    r_stop = pt_client.post(f"/api/v1/software-time-entries/{timer_id}/timer/stop", headers=hdr)
    assert r_stop.status_code == 200, r_stop.text
    assert r_stop.json()["duration_minutes"] >= 1

    # 2. Log manual 120 minutes (2.00 hrs) on the same project_task_id & approve it
    r_man = pt_client.post(
        "/api/v1/software-time-entries/manual",
        json={
            "project_task_id": str(task.id),
            "duration_minutes": 120,
            "work_date": date.today().isoformat(),
            "is_billable": True,
            "notes": "Completed auth refactor",
        },
        headers=hdr,
    )
    assert r_man.status_code == 201, r_man.text
    man_id = r_man.json()["id"]

    # The task list calculates actual_hours from the timer and manual entries
    def listed_actual_hours():
        r = pt_client.get(f"/api/v1/software-projects/{project.id}/tasks", headers=hdr)
        assert r.status_code == 200, r.text
        return {row["id"]: row["actual_hours"] for row in r.json()}[str(task.id)]

    timer_minutes = r_stop.json()["duration_minutes"]
    assert listed_actual_hours() == round((timer_minutes + 120) / 60, 2)

    # Approve manual entry and generate T&M invoice from project_task_id time
    assert pt_client.post(f"/api/v1/software-time-entries/{man_id}/approve-billing", headers=hdr).status_code == 200

    today = date.today()
    r_inv = pt_client.post(
        "/api/v1/software-invoices/generate-from-time",
        json={
            "contract_id": str(contract.id),
            "period_start": (today - timedelta(days=1)).isoformat(),
            "period_end": (today + timedelta(days=1)).isoformat(),
            "tax_percent": 0,
            "dry_run": False,
        },
        headers=hdr,
    )
    assert r_inv.status_code == 201, r_inv.text
    inv = r_inv.json()
    assert Decimal(str(inv["subtotal"])) == Decimal("5000.00")  # 2 hrs * 2500
    assert "[APP-101] Refactor Auth Screen" in inv["items"][0]["description"]

    # 3. Link the task to an activity: activity-only entries still count, and an entry carrying both links counts once
    activity = Activity(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        assigned_to=user.id,
        title="Auth QA Activity",
        activity_type="Task",
    )
    db_session.add(activity)
    db_session.add(ActivityLink(tenant_id=tenant.id, activity_id=activity.id, module="software_project", record_id=project.id))
    task.activity_id = activity.id
    db_session.commit()

    for minutes, links in (
        (60, {"activity_id": str(activity.id)}),
        (30, {"activity_id": str(activity.id), "project_task_id": str(task.id)}),
    ):
        r = pt_client.post(
            "/api/v1/software-time-entries/manual",
            json={**links, "duration_minutes": minutes, "work_date": today.isoformat(), "is_billable": True},
            headers=hdr,
        )
        assert r.status_code == 201, r.text
        assert pt_client.post(f"/api/v1/software-time-entries/{r.json()['id']}/approve-billing", headers=hdr).status_code == 200

    # 4. Another tenant's data is neither counted, billed nor writable
    other = Tenant(id=uuid.uuid4(), name="Other Labs", industry="software", status="Active")
    other_task = SoftwareProjectTask(id=uuid.uuid4(), tenant_id=other.id, project_id=project.id, title="Foreign task")
    db_session.add_all([other, other_task])
    db_session.add(
        SoftwareTimeEntry(
            tenant_id=other.id,
            project_task_id=task.id,
            user_id=user.id,
            duration_minutes=600,
            work_date=today,
            source="manual",
            is_billable=True,
            billing_status="Approved",
        )
    )
    db_session.commit()

    assert listed_actual_hours() == round((timer_minutes + 120 + 60 + 30) / 60, 2)
    r_foreign = pt_client.post(
        "/api/v1/software-time-entries/manual",
        json={"project_task_id": str(other_task.id), "duration_minutes": 15},
        headers=hdr,
    )
    assert r_foreign.status_code == 404, r_foreign.text

    # A contract allows one active invoice per exact billing period, so this one uses a different start date
    r_inv2 = pt_client.post(
        "/api/v1/software-invoices/generate-from-time",
        json={
            "contract_id": str(contract.id),
            "period_start": today.isoformat(),
            "period_end": (today + timedelta(days=1)).isoformat(),
            "tax_percent": 0,
            "dry_run": False,
        },
        headers=hdr,
    )
    assert r_inv2.status_code == 201, r_inv2.text
    assert Decimal(str(r_inv2.json()["subtotal"])) == Decimal("3750.00")  # 1.5 hrs * 2500
    assert sorted(item["description"] for item in r_inv2.json()["items"]) == sorted(
        [f"Auth QA Activity ({today.isoformat()})", f"[APP-101] Refactor Auth Screen ({today.isoformat()})"]
    )
