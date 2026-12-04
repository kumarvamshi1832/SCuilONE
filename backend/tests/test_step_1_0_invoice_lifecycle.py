"""Step 1.0 tests: Software Invoice status transitions (Draft->Sent, Draft->Void, Sent->Void),
payment recording, payment reversal, and credit note creation.

Uses isolated `db_session` from `tests/conftest.py` (never the real DATABASE_URL).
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
from app.models.contact import Contact
from app.models.industry_pack import IndustryPack
from app.models.permission import Permission
from app.models.refresh_session import RefreshSession
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.software_contract import SoftwareContract
from app.models.software_estimate import SoftwareEstimate
from app.models.software_project import SoftwareProject
from app.models.software_requirement import SoftwareRequirement
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole


@pytest.fixture()
def inv_client(db_session):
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


def _seed_invoice_world(db):
    tenant = Tenant(
        id=uuid.uuid4(),
        name=f"Inv Co {uuid.uuid4().hex[:5]}",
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
        full_name="Finance Lead",
        email=f"fin-{uuid.uuid4().hex[:6]}@example.com",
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
        "software_invoice.create",
        "software_invoice.view",
        "software_invoice.send",
        "software_invoice.cancel",
        "software_invoice.payment.create",
        "software_invoice.payment.reverse",
        "software_invoice.credit_note.create",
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

    acct = Account(id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, name="Billing Client", status="Active")
    db.add(acct)
    db.flush()

    contact = Contact(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        account_id=acct.id,
        full_name="Billing Contact",
        email=f"bcon-{uuid.uuid4().hex[:6]}@example.com",
    )
    db.add(contact)
    db.flush()

    req = SoftwareRequirement(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        account_id=acct.id,
        contact_id=contact.id,
        title="Fixed Req",
        description="Build app",
        software_type="Web Application",
        currency="INR",
        priority="High",
        status="Approved",
    )
    db.add(req)
    db.flush()

    est = SoftwareEstimate(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        assigned_to=user.id,
        software_requirement_id=req.id,
        account_id=acct.id,
        contact_id=contact.id,
        estimate_number=f"EST-{uuid.uuid4().hex[:6]}",
        title="Fixed Est",
        billing_type="Fixed Price",
        subtotal=Decimal("100000.00"),
        tax_amount=Decimal("0.00"),
        total_amount=Decimal("100000.00"),
        status="Accepted",
    )
    db.add(est)
    db.flush()

    contract = SoftwareContract(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        assigned_to=user.id,
        software_estimate_id=est.id,
        account_id=acct.id,
        contact_id=contact.id,
        contract_number=f"CON-{uuid.uuid4().hex[:6]}",
        title="Fixed Contract",
        billing_type="Fixed Price",
        contract_value=Decimal("100000.00"),
        currency="INR",
        status="Signed",
        scope_of_work="Scope",
        deliverables="Deliverables",
    )
    db.add(contract)
    db.flush()

    project = SoftwareProject(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        software_contract_id=contract.id,
        project_manager_id=user.id,
        project_number=f"PRJ-{uuid.uuid4().hex[:6]}",
        name="Fixed Project",
        scope_of_work="Scope",
        deliverables="Deliverables",
        status="Active",
        priority="High",
        budget=Decimal("100000.00"),
        currency="INR",
        start_date=date.today(),
    )
    db.add(project)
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
    return tenant, user, contract, project, {"Authorization": f"Bearer {token}"}


def _create_draft_invoice(client, headers, project_id, contract_id, amount="10000.00"):
    res = client.post(
        "/api/v1/software-invoices/",
        json={
            "project_id": str(project_id),
            "software_contract_id": str(contract_id),
            "due_date": (date.today() + timedelta(days=15)).isoformat(),
            "items": [
                {
                    "description": "Milestone 1",
                    "quantity": "1",
                    "unit_price": amount,
                    "tax_percent": "18.00",
                }
            ],
        },
        headers=headers,
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_step_1_0_draft_to_void_and_sent_to_void(db_session, inv_client):
    _tenant, _user, contract, project, headers = _seed_invoice_world(db_session)

    # Draft -> Void
    inv1 = _create_draft_invoice(inv_client, headers, project.id, contract.id)
    r_void1 = inv_client.patch(
        f"/api/v1/software-invoices/{inv1['id']}/status",
        json={"status": "Void"},
        headers=headers,
    )
    assert r_void1.status_code == 200, r_void1.text
    assert r_void1.json()["status"] == "Void"

    # Draft -> Sent -> Void
    inv2 = _create_draft_invoice(inv_client, headers, project.id, contract.id)
    r_sent = inv_client.patch(
        f"/api/v1/software-invoices/{inv2['id']}/status",
        json={"status": "Sent"},
        headers=headers,
    )
    assert r_sent.status_code == 200, r_sent.text
    assert r_sent.json()["status"] == "Sent"

    r_void2 = inv_client.patch(
        f"/api/v1/software-invoices/{inv2['id']}/status",
        json={"status": "Void"},
        headers=headers,
    )
    assert r_void2.status_code == 200, r_void2.text
    assert r_void2.json()["status"] == "Void"


def test_step_1_0_payment_reversal_and_credit_note(db_session, inv_client):
    _tenant, _user, contract, project, headers = _seed_invoice_world(db_session)

    inv = _create_draft_invoice(inv_client, headers, project.id, contract.id, amount="10000.00")
    # Subtotal 10000 + 18% tax = 11800
    r_sent = inv_client.patch(
        f"/api/v1/software-invoices/{inv['id']}/status",
        json={"status": "Sent"},
        headers=headers,
    )
    assert r_sent.status_code == 200, r_sent.text

    # Record partial payment (5000)
    r_pay = inv_client.post(
        f"/api/v1/software-invoices/{inv['id']}/payments",
        json={
            "amount": "5000.00",
            "payment_method": "NEFT",
            "transaction_reference": f"TXN-{uuid.uuid4().hex[:8]}",
        },
        headers=headers,
    )
    assert r_pay.status_code == 201, r_pay.text
    pay_body = r_pay.json()
    assert pay_body["status"] == "Partially Paid"
    payment_id = pay_body["payments"][0]["id"]

    # Reverse payment
    r_rev = inv_client.post(
        f"/api/v1/software-invoices/{inv['id']}/payments/{payment_id}/reverse",
        json={"reason": "Bounced transfer"},
        headers=headers,
    )
    assert r_rev.status_code == 200, r_rev.text
    assert r_rev.json()["status"] == "Sent"

    # Issue credit note for partial amount (1800)
    r_cn = inv_client.post(
        f"/api/v1/software-invoices/{inv['id']}/credit-notes",
        json={"amount": "1800.00", "reason": "Goodwill adjustment"},
        headers=headers,
    )
    assert r_cn.status_code == 201, r_cn.text
    cn_body = r_cn.json()
    assert Decimal(str(cn_body["credited_amount"])) == Decimal("1800.00")
    assert Decimal(str(cn_body["balance_due"])) == Decimal("10000.00")
