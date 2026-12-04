"""Phase 1 tests: Monthly Retainer billing model, carry-forward/overage ledgers,
generate-from-time (T&M & Retainer, dry_run), double-billing protection (including concurrent attempts),
void release, Invoiced time entry guards, and Fixed Price rejection.

Uses isolated `db_engine` and `db_session` from `tests/conftest.py` (never the real DATABASE_URL).
Compatible with SQLite and PostgreSQL via TEST_DATABASE_URL.
"""

import importlib
import pkgutil
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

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
from app.models.permission import Permission
from app.models.refresh_session import RefreshSession
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.software_contract import SoftwareContract
from app.models.software_estimate import SoftwareEstimate
from app.models.software_invoice import SoftwareInvoiceItem, SoftwareRetainerPeriodLedger
from app.models.software_project import SoftwareProject
from app.models.software_requirement import SoftwareRequirement
from app.models.software_time_entry import SoftwareTimeEntry
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole


@pytest.fixture()
def p1_client(db_session):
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


def _seed_sw_tenant(db):
    tenant = Tenant(
        id=uuid.uuid4(),
        name=f"Retainer Co {uuid.uuid4().hex[:5]}",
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
            description="Software Pack",
            version="1.0.0",
            is_active=True,
            default_config={
                "enabled_modules": [
                    "leads", "contacts", "accounts", "deals", "activities",
                    "software_requirements", "software_estimates", "software_contracts",
                    "software_projects", "software_invoices", "software_time_entries",
                    "software_delivery_reports",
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
            overrides={"enabled_modules": pack.default_config["enabled_modules"]},
        )
    )

    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="Delivery Manager",
        email=f"dm-{uuid.uuid4().hex[:6]}@example.com",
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

    for pname in (
        "activity.create", "activity.view", "activity.update", "activity.delete",
        "software_requirement.create", "software_requirement.view",
        "software_estimate.create", "software_estimate.view", "software_estimate.update",
        "software_contract.create", "software_contract.view", "software_contract.update",
        "software_project.create", "software_project.view", "software_project.update",
        "software_invoice.create", "software_invoice.view", "software_invoice.send", "software_invoice.cancel",
    ):
        perm = db.query(Permission).filter(Permission.name == pname).first()
        if not perm:
            perm = Permission(id=uuid.uuid4(), name=pname, description=pname)
            db.add(perm)
            db.flush()
        exists = (
            db.query(RolePermission)
            .filter(RolePermission.role_id == role.id, RolePermission.permission_id == perm.id)
            .first()
        )
        if not exists:
            db.add(RolePermission(role_id=role.id, permission_id=perm.id))

    acct = Account(id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, name="Acme Client", status="Active")
    db.add(acct)
    db.flush()

    contact = Contact(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        account_id=acct.id,
        full_name="Acme Buyer",
        email=f"buyer-{uuid.uuid4().hex[:6]}@example.com",
    )
    db.add(contact)
    db.flush()

    req = SoftwareRequirement(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        account_id=acct.id,
        contact_id=contact.id,
        title="Platform Retainer Req",
        description="Ongoing engineering",
        software_type="Web Application",
        currency="INR",
        priority="High",
        status="Approved",
    )
    db.add(req)
    db.flush()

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
    return tenant, user, acct, contact, req, {"Authorization": f"Bearer {token}"}


def _seed_project_with_task(db, tenant_id, user_id, contract):
    proj = SoftwareProject(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        created_by=user_id,
        software_contract_id=contract.id,
        project_manager_id=user_id,
        project_number=f"PRJ-{uuid.uuid4().hex[:6]}",
        name=f"Project {contract.contract_number}",
        scope_of_work="Scope",
        deliverables="Deliverables",
        status="Active",
        priority="High",
        budget=Decimal(str(contract.contract_value or 0)),
        currency=contract.currency or "INR",
        start_date=date(2026, 1, 1),
    )
    db.add(proj)
    db.flush()

    task = Activity(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        created_by=user_id,
        assigned_to=user_id,
        title="Backend Engineering",
        activity_type="Task",
        status="In Progress",
        priority="High",
    )
    db.add(task)
    db.flush()

    db.add(ActivityLink(tenant_id=tenant_id, activity_id=task.id, module="software_project", record_id=proj.id))
    db.commit()
    return proj, task


def _add_time_entry(db, tenant_id, user_id, task_id, minutes: int, work_date: date, billing_status: str = "Approved"):
    entry = SoftwareTimeEntry(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        activity_id=task_id,
        user_id=user_id,
        duration_minutes=minutes,
        work_date=work_date,
        notes="Engineering work",
        is_billable=True,
        billing_status=billing_status,
        source="manual",
    )
    db.add(entry)
    db.commit()
    return entry


def test_retainer_validation_and_contract_copy_and_signing_without_milestones(db_session, p1_client):
    _tenant, _user, _acct, _contact, req, headers = _seed_sw_tenant(db_session)

    # Missing retainer_amount / billing_cycle -> 422
    r_bad = p1_client.post(
        "/api/v1/software-estimates/",
        json={
            "software_requirement_id": str(req.id),
            "title": "Bad Retainer",
            "billing_type": "Monthly Retainer",
            "items": [{"item_name": "Retainer", "quantity": "1", "unit_price": "50000"}],
        },
        headers=headers,
    )
    assert r_bad.status_code == 422

    # Valid Monthly Retainer estimate
    r_est = p1_client.post(
        "/api/v1/software-estimates/",
        json={
            "software_requirement_id": str(req.id),
            "title": "Monthly Retainer Plan",
            "billing_type": "Monthly Retainer",
            "retainer_amount": "50000.00",
            "included_hours": "40.00",
            "overage_hourly_rate": "1500.00",
            "billing_cycle": "Monthly",
            "unused_hours_policy": "Carry Forward",
            "items": [{"item_name": "Monthly Support", "quantity": "1", "unit_price": "50000"}],
        },
        headers=headers,
    )
    assert r_est.status_code == 201, r_est.text
    est = r_est.json()
    assert est["billing_type"] == "Monthly Retainer"
    assert Decimal(str(est["retainer_amount"])) == Decimal("50000.00")

    # Send -> Accept estimate
    assert p1_client.put(f"/api/v1/software-estimates/{est['id']}", json={"status": "Sent", "expiry_date": "2027-12-31"}, headers=headers).status_code == 200
    assert p1_client.put(f"/api/v1/software-estimates/{est['id']}", json={"status": "Accepted"}, headers=headers).status_code == 200

    # Retainer contract with milestones must be rejected (422)
    r_con_ms = p1_client.post(
        "/api/v1/software-contracts/",
        json={
            "software_estimate_id": est["id"],
            "scope_of_work": "Support",
            "deliverables": "SLA",
            "payment_milestones": [{"sequence": 1, "name": "All", "percentage": "100"}],
        },
        headers=headers,
    )
    assert r_con_ms.status_code == 422

    # Retainer contract without milestones succeeds & copies snapshot + fields
    r_con = p1_client.post(
        "/api/v1/software-contracts/",
        json={
            "software_estimate_id": est["id"],
            "scope_of_work": "Support",
            "deliverables": "SLA",
        },
        headers=headers,
    )
    assert r_con.status_code == 201, r_con.text
    con = r_con.json()
    assert con["billing_type"] == "Monthly Retainer"
    assert Decimal(str(con["retainer_amount"])) == Decimal("50000.00")
    assert con["billing_cycle"] == "Monthly"
    assert con["unused_hours_policy"] == "Carry Forward"
    assert con["estimate_snapshot"]["billing_type"] == "Monthly Retainer"

    # Signing a Monthly Retainer contract (with 0 payment milestones) works cleanly
    assert p1_client.patch(f"/api/v1/software-contracts/{con['id']}", json={"status": "Sent"}, headers=headers).status_code == 200
    r_sign = p1_client.patch(f"/api/v1/software-contracts/{con['id']}", json={"status": "Signed"}, headers=headers)
    assert r_sign.status_code == 200, r_sign.text
    assert r_sign.json()["status"] == "Signed"

    # Estimate & Contract PDFs render cleanly for Monthly Retainer
    assert p1_client.get(f"/api/v1/software-estimates/{est['id']}/pdf", headers=headers).status_code == 200
    assert p1_client.get(f"/api/v1/software-contracts/{con['id']}/pdf", headers=headers).status_code == 200


def test_retainer_carry_forward_overage_overlap_and_void_release(db_session, p1_client):
    tenant, user, acct, contact, req, headers = _seed_sw_tenant(db_session)

    est = SoftwareEstimate(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, assigned_to=user.id,
        software_requirement_id=req.id, account_id=acct.id, contact_id=contact.id,
        estimate_number=f"EST-{uuid.uuid4().hex[:5]}", title="Retainer",
        billing_type="Monthly Retainer", retainer_amount=Decimal("40000.00"),
        included_hours=Decimal("10.00"), overage_hourly_rate=Decimal("1000.00"),
        billing_cycle="Monthly", unused_hours_policy="Carry Forward",
        subtotal=Decimal("40000.00"), tax_amount=Decimal("0.00"), total_amount=Decimal("40000.00"),
        status="Accepted",
    )
    db_session.add(est)
    db_session.flush()

    contract = SoftwareContract(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, assigned_to=user.id,
        software_estimate_id=est.id, account_id=acct.id, contact_id=contact.id,
        contract_number=f"CON-{uuid.uuid4().hex[:5]}", title="Retainer Contract",
        billing_type="Monthly Retainer", retainer_amount=Decimal("40000.00"),
        included_hours=Decimal("10.00"), overage_hourly_rate=Decimal("1000.00"),
        billing_cycle="Monthly", unused_hours_policy="Carry Forward",
        contract_value=Decimal("40000.00"), currency="INR", status="Signed",
        scope_of_work="Scope", deliverables="Deliverables",
    )
    db_session.add(contract)
    db_session.commit()
    project, task = _seed_project_with_task(db_session, tenant.id, user.id, contract)

    # Manual POST /software-invoices/ must reject Monthly Retainer
    r_manual = p1_client.post(
        "/api/v1/software-invoices/",
        json={
            "project_id": str(project.id),
            "software_contract_id": str(contract.id),
            "items": [{"description": "Manual", "quantity": "1", "unit_price": "40000"}],
        },
        headers=headers,
    )
    assert r_manual.status_code == 400

    # Period 1 (Jan): 6 hours used out of 10 included -> 4 hours carried out, no overage
    te_jan = _add_time_entry(db_session, tenant.id, user.id, task.id, 360, date(2026, 1, 15))

    # Dry run first: writes nothing
    r_dry = p1_client.post(
        "/api/v1/software-invoices/generate-from-time",
        json={
            "project_id": str(project.id),
            "period_start": "2026-01-01",
            "period_end": "2026-01-31",
            "dry_run": True,
        },
        headers=headers,
    )
    assert r_dry.status_code == 200, r_dry.text
    dry_body = r_dry.json()
    assert dry_body["dry_run"] is True
    assert Decimal(dry_body["total_amount"]) == Decimal("40000.00")
    assert Decimal(dry_body["retainer_ledger"]["carried_out_hours"]) == Decimal("4.00")
    db_session.refresh(te_jan)
    assert te_jan.billing_status == "Approved"

    # Real Period 1 generation
    r_p1 = p1_client.post(
        "/api/v1/software-invoices/generate-from-time",
        json={
            "project_id": str(project.id),
            "period_start": "2026-01-01",
            "period_end": "2026-01-31",
        },
        headers=headers,
    )
    assert r_p1.status_code == 201, r_p1.text
    p1_body = r_p1.json()
    assert len(p1_body["items"]) == 1
    assert Decimal(str(p1_body["total_amount"])) == Decimal("40000.00")
    assert Decimal(p1_body["retainer_ledger"]["carried_out_hours"]) == Decimal("4.00")

    # Overlapping period must be rejected with 409
    r_overlap = p1_client.post(
        "/api/v1/software-invoices/generate-from-time",
        json={
            "contract_id": str(contract.id),
            "period_start": "2026-01-15",
            "period_end": "2026-02-15",
        },
        headers=headers,
    )
    assert r_overlap.status_code == 409

    # Period 2 (Feb): 10 included + 4 carried in = 14 available; log 16 hours -> 2 hours overage = 2000
    te_feb = _add_time_entry(db_session, tenant.id, user.id, task.id, 960, date(2026, 2, 10))
    r_p2 = p1_client.post(
        "/api/v1/software-invoices/generate-from-time",
        json={
            "contract_id": str(contract.id),
            "period_start": "2026-02-01",
            "period_end": "2026-02-28",
        },
        headers=headers,
    )
    assert r_p2.status_code == 201, r_p2.text
    p2_body = r_p2.json()
    assert len(p2_body["items"]) == 2
    assert Decimal(str(p2_body["total_amount"])) == Decimal("42000.00")
    assert Decimal(p2_body["retainer_ledger"]["carried_in_hours"]) == Decimal("4.00")
    assert Decimal(p2_body["retainer_ledger"]["overage_hours"]) == Decimal("2.00")

    # Invoiced time entry cannot be edited, deleted, or rejected (409)
    assert p1_client.patch(f"/api/v1/software-time-entries/{te_feb.id}", json={"duration_minutes": 120}, headers=headers).status_code == 409
    assert p1_client.delete(f"/api/v1/software-time-entries/{te_feb.id}", headers=headers).status_code == 409
    assert p1_client.post(f"/api/v1/software-time-entries/{te_feb.id}/reject-billing", headers=headers).status_code == 409

    # Voiding Period 2 invoice releases time entry and ledger row so Period 2 can be re-billed
    r_void = p1_client.patch(
        f"/api/v1/software-invoices/{p2_body['id']}/status",
        json={"status": "Void"},
        headers=headers,
    )
    assert r_void.status_code == 200, r_void.text
    db_session.refresh(te_feb)
    assert te_feb.billing_status == "Approved"
    assert te_feb.invoice_id is None
    assert (
        db_session.query(SoftwareRetainerPeriodLedger)
        .filter(SoftwareRetainerPeriodLedger.invoice_id == uuid.UUID(p2_body["id"]))
        .first()
        is None
    )

    # Re-generate Period 2 succeeds cleanly
    r_p2_again = p1_client.post(
        "/api/v1/software-invoices/generate-from-time",
        json={
            "contract_id": str(contract.id),
            "period_start": "2026-02-01",
            "period_end": "2026-02-28",
        },
        headers=headers,
    )
    assert r_p2_again.status_code == 201, r_p2_again.text


def test_tm_generate_from_time_double_billing_and_fixed_price_rejection(db_session, db_engine, p1_client):
    tenant, user, acct, contact, req, headers = _seed_sw_tenant(db_session)

    # 1. Fixed Price contract must reject generate-from-time
    fp_est = SoftwareEstimate(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, assigned_to=user.id,
        software_requirement_id=req.id, account_id=acct.id, contact_id=contact.id,
        estimate_number=f"EST-FP-{uuid.uuid4().hex[:5]}", title="FP Est",
        billing_type="Fixed Price", subtotal=Decimal("50000"), tax_amount=Decimal("0"),
        total_amount=Decimal("50000"), status="Accepted",
    )
    db_session.add(fp_est)
    db_session.flush()
    fp_con = SoftwareContract(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, assigned_to=user.id,
        software_estimate_id=fp_est.id, account_id=acct.id, contact_id=contact.id,
        contract_number=f"CON-FP-{uuid.uuid4().hex[:5]}", title="FP Con",
        billing_type="Fixed Price", contract_value=Decimal("50000"), currency="INR",
        status="Signed", scope_of_work="Scope", deliverables="Deliverables",
    )
    db_session.add(fp_con)
    db_session.commit()
    fp_proj, _ = _seed_project_with_task(db_session, tenant.id, user.id, fp_con)

    r_fp = p1_client.post(
        "/api/v1/software-invoices/generate-from-time",
        json={"project_id": str(fp_proj.id), "period_start": "2026-03-01", "period_end": "2026-03-31"},
        headers=headers,
    )
    assert r_fp.status_code == 400

    # 2. Time & Material generate-from-time + cannot bill twice + void release + concurrent protection
    tm_est = SoftwareEstimate(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, assigned_to=user.id,
        software_requirement_id=req.id, account_id=acct.id, contact_id=contact.id,
        estimate_number=f"EST-TM-{uuid.uuid4().hex[:5]}", title="TM Est",
        billing_type="Time & Material", hourly_rate=Decimal("2000.00"),
        subtotal=Decimal("20000"), tax_amount=Decimal("0"), total_amount=Decimal("20000"),
        status="Accepted",
    )
    db_session.add(tm_est)
    db_session.flush()
    tm_con = SoftwareContract(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, assigned_to=user.id,
        software_estimate_id=tm_est.id, account_id=acct.id, contact_id=contact.id,
        contract_number=f"CON-TM-{uuid.uuid4().hex[:5]}", title="TM Con",
        billing_type="Time & Material", hourly_rate=Decimal("2000.00"),
        contract_value=Decimal("20000"), currency="INR", status="Signed",
        scope_of_work="Scope", deliverables="Deliverables",
    )
    db_session.add(tm_con)
    db_session.commit()
    tm_proj, tm_task = _seed_project_with_task(db_session, tenant.id, user.id, tm_con)

    te1 = _add_time_entry(db_session, tenant.id, user.id, tm_task.id, 180, date(2026, 3, 5))  # 3 hrs @ 2000 = 6000

    # Two concurrent attempts to invoice the same T&M entry -> exactly one succeeds (201), the other gets 400/409
    SessionFactory = sessionmaker(autocommit=False, autoflush=False, bind=db_engine)
    import app.routes as routes_pkg

    def _per_request_db():
        local_db = SessionFactory()
        try:
            yield local_db
        finally:
            local_db.close()

    prev_overrides = dict(app.dependency_overrides)
    conc_overrides = {
        core_deps.get_db: _per_request_db,
        core_modules.get_db: _per_request_db,
        core_perms.get_db: _per_request_db,
    }
    for _imp, modname, _ispkg in pkgutil.iter_modules(routes_pkg.__path__):
        mod = importlib.import_module(f"app.routes.{modname}")
        if hasattr(mod, "get_db"):
            conc_overrides[mod.get_db] = _per_request_db
    app.dependency_overrides.clear()
    app.dependency_overrides.update(conc_overrides)

    def _attempt_generate():
        c = TestClient(app)
        return c.post(
            "/api/v1/software-invoices/generate-from-time",
            json={"project_id": str(tm_proj.id), "period_start": "2026-03-01", "period_end": "2026-03-31"},
            headers=headers,
        ).status_code

    try:
        if db_session.bind.dialect.name == "postgresql":
            with ThreadPoolExecutor(max_workers=2) as pool:
                f1 = pool.submit(_attempt_generate)
                f2 = pool.submit(_attempt_generate)
                codes = sorted([f1.result(), f2.result()])
        else:
            # SQLite StaticPool shares a single C connection; concurrent threads can segfault on Windows Python 3.14.
            c1 = p1_client.post(
                "/api/v1/software-invoices/generate-from-time",
                json={"project_id": str(tm_proj.id), "period_start": "2026-03-01", "period_end": "2026-03-31"},
                headers=headers,
            ).status_code
            c2 = p1_client.post(
                "/api/v1/software-invoices/generate-from-time",
                json={"project_id": str(tm_proj.id), "period_start": "2026-03-01", "period_end": "2026-03-31"},
                headers=headers,
            ).status_code
            codes = sorted([c1, c2])
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev_overrides)

    assert codes[0] == 201
    assert codes[1] in (400, 409)

    active_items = (
        db_session.query(SoftwareInvoiceItem)
        .filter(
            SoftwareInvoiceItem.time_entry_id == te1.id,
            SoftwareInvoiceItem.is_voided.is_(False),
        )
        .all()
    )
    assert len(active_items) == 1
