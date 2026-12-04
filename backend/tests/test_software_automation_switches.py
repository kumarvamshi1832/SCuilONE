"""Tests for Software CRM auto-create switches and TenantIndustryConfig.overrides (FIX A).

Uses isolated `db_session` from `tests/conftest.py` (never the real DATABASE_URL).
Run on Windows:
    set SCUILONE_DISABLE_LIVE_SMTP=1
    python -m pytest -v tests/test_software_automation_switches.py
"""

import importlib
import pkgutil
import uuid
from datetime import datetime, timedelta, timezone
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
from app.models.customer_portal import CustomerPortalUser
from app.models.deal import Deal
from app.models.industry_pack import IndustryPack
from app.models.permission import Permission
from app.models.refresh_session import RefreshSession
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.software_contract import SoftwareContract
from app.models.software_contract_milestone import SoftwareContractMilestone
from app.models.software_crm_lifecycle import SoftwareProjectPhase
from app.models.software_estimate import SoftwareEstimate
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


@pytest.fixture()
def sw_client(db_session):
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


def _seed_sw_tenant(db, overrides: dict | None = None):
    tenant = Tenant(
        id=uuid.uuid4(),
        name=f"SW Co {uuid.uuid4().hex[:5]}",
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
                    "software_projects", "software_invoices",
                ]
            },
        )
        db.add(pack)
        db.flush()

    if overrides is not None:
        db.add(
            TenantIndustryConfig(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                industry_pack_id=pack.id,
                overrides=overrides,
            )
        )

    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="SW Owner",
        email=f"owner-{uuid.uuid4().hex[:6]}@example.com",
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
        "industry_config.update",
        "software_contract.view",
        "software_contract.update",
        "software_estimate.view",
        "software_estimate.update",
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

    acct = Account(id=uuid.uuid4(), tenant_id=tenant.id, created_by=user.id, name="Client Corp", status="Active")
    db.add(acct)
    db.flush()

    contact = Contact(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        account_id=acct.id,
        full_name="Client Contact",
        email=f"client-{uuid.uuid4().hex[:6]}@example.com",
    )
    db.add(contact)
    db.flush()

    deal = Deal(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        account_id=acct.id,
        contact_id=contact.id,
        name="MVP Deal",
        stage="Proposal",
        amount=100000.0,
    )
    db.add(deal)
    db.flush()

    seed_req = SoftwareRequirement(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        account_id=acct.id,
        contact_id=contact.id,
        title="Seed Requirement",
        description="Seed requirement for contract",
        software_type="Web Application",
        currency="INR",
        priority="High",
        status="Approved",
    )
    db.add(seed_req)
    db.flush()

    seed_est = SoftwareEstimate(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        assigned_to=user.id,
        software_requirement_id=seed_req.id,
        deal_id=deal.id,
        account_id=acct.id,
        contact_id=contact.id,
        estimate_number=f"EST-SEED-{uuid.uuid4().hex[:5]}",
        title="Seed Estimate",
        billing_type="Fixed Price",
        subtotal=Decimal("100000.00"),
        tax_amount=Decimal("0.00"),
        total_amount=Decimal("100000.00"),
        status="Accepted",
    )
    db.add(seed_est)
    db.flush()

    contract = SoftwareContract(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        assigned_to=user.id,
        software_estimate_id=seed_est.id,
        deal_id=deal.id,
        account_id=acct.id,
        contact_id=contact.id,
        contract_number=f"CON-{uuid.uuid4().hex[:6]}",
        title="MVP Contract",
        billing_type="Fixed Price",
        contract_value=Decimal("100000.00"),
        status="Sent",
        scope_of_work="MVP scope of work",
        deliverables="MVP deliverables",
    )
    db.add(contract)
    db.flush()

    ms = SoftwareContractMilestone(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        contract_id=contract.id,
        sequence=1,
        name="30% Advance",
        percentage=Decimal("30.00"),
        amount=Decimal("30000.00"),
        status="Pending",
    )
    db.add(ms)
    db.commit()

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
    headers = {
        "Authorization": f"Bearer {create_access_token({'user_id': str(user.id), 'tenant_id': str(tenant.id), 'email': user.email, 'mfa_verified': True, 'token_type': 'access', 'sid': str(sid)})}"
    }
    return tenant, user, acct, contact, deal, contract, ms, headers


def test_flag_off_signing_creates_no_project(db_session):
    tenant, user, _acct, _contact, deal, contract, ms, _headers = _seed_sw_tenant(
        db_session,
        overrides={"settings": {"auto_create_project_on_contract_sign": False}},
    )
    contract.status = "Signed"
    proj = on_software_contract_signed(db_session, tenant.id, contract, actor_user_id=user.id)
    db_session.commit()

    assert proj is None
    assert db_session.query(SoftwareProject).filter(SoftwareProject.tenant_id == tenant.id).count() == 0
    db_session.refresh(ms)
    assert ms.status == "Pending"
    db_session.refresh(deal)
    assert deal.stage == "Proposal"


def test_flag_on_signing_creates_project_phase_ready_milestone_and_closes_deal(db_session):
    tenant, user, _acct, _contact, deal, contract, ms, _headers = _seed_sw_tenant(
        db_session,
        overrides={"settings": {"auto_create_project_on_contract_sign": True}},
    )
    contract.status = "Signed"
    proj = on_software_contract_signed(db_session, tenant.id, contract, actor_user_id=user.id)
    db_session.commit()

    assert proj is not None
    assert db_session.query(SoftwareProject).filter(SoftwareProject.tenant_id == tenant.id).count() == 1
    phases = (
        db_session.query(SoftwareProjectPhase)
        .filter(SoftwareProjectPhase.tenant_id == tenant.id, SoftwareProjectPhase.project_id == proj.id)
        .all()
    )
    assert len(phases) == 1
    assert phases[0].sequence == 1

    db_session.refresh(ms)
    assert ms.status == "Ready"
    db_session.refresh(deal)
    assert deal.stage == "Closed Won"


def test_signing_twice_or_two_portal_users_creates_only_one_project(db_session, sw_client):
    tenant, user, acct, contact, _deal, contract, _ms, _headers = _seed_sw_tenant(
        db_session,
        overrides={"settings": {"auto_create_project_on_contract_sign": True}},
    )
    p1 = CustomerPortalUser(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        account_id=acct.id,
        contact_id=contact.id,
        email=f"p1-{uuid.uuid4().hex[:5]}@example.com",
        password_hash=hash_password("Pass@12345"),
        status="Active",
    )
    contact2 = Contact(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        account_id=acct.id,
        full_name="Client Contact 2",
        email=f"c2-{uuid.uuid4().hex[:5]}@example.com",
    )
    db_session.add(contact2)
    db_session.flush()
    p2 = CustomerPortalUser(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        account_id=acct.id,
        contact_id=contact2.id,
        email=contact2.email,
        password_hash=hash_password("Pass@12345"),
        status="Active",
    )
    db_session.add_all([p1, p2])
    db_session.commit()

    r1 = sw_client.post(
        f"/api/v1/customer-portal/software/contracts/{contract.id}/sign",
        json={"signer_name": "Signer One", "document_url": "https://example.com/s1.pdf", "consent_accepted": True},
        headers={"Authorization": f"Bearer {make_access_token(p1)}"},
    )
    assert r1.status_code == 200

    # Second portal user attempt (already signed -> 409) + direct idempotent hook call
    r2 = sw_client.post(
        f"/api/v1/customer-portal/software/contracts/{contract.id}/sign",
        json={"signer_name": "Signer Two", "document_url": "https://example.com/s2.pdf", "consent_accepted": True},
        headers={"Authorization": f"Bearer {make_access_token(p2)}"},
    )
    assert r2.status_code == 409

    proj_again = on_software_contract_signed(db_session, tenant.id, contract, actor_user_id=user.id)
    assert proj_again is not None
    assert db_session.query(SoftwareProject).filter(SoftwareProject.tenant_id == tenant.id).count() == 1


def test_tenant_with_config_row_and_no_flags_signing_still_succeeds(db_session, sw_client):
    tenant, _user, acct, contact, _deal, contract, _ms, _headers = _seed_sw_tenant(
        db_session,
        overrides={"enabled_modules": ["software_contracts", "software_projects"]},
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

    res = sw_client.post(
        f"/api/v1/customer-portal/software/contracts/{contract.id}/sign",
        json={"signer_name": "Client Signer", "document_url": "https://example.com/signed.pdf", "consent_accepted": True},
        headers={"Authorization": f"Bearer {make_access_token(p_user)}"},
    )
    assert res.status_code == 200
    assert db_session.query(SoftwareProject).filter(SoftwareProject.tenant_id == tenant.id).count() == 0


def test_accepted_estimate_with_flag_on_creates_one_draft_contract(db_session):
    tenant, user, acct, contact, deal, _contract, _ms, _headers = _seed_sw_tenant(
        db_session,
        overrides={"settings": {"auto_create_contract_on_estimate_accept": True}},
    )
    req = SoftwareRequirement(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        created_by=user.id,
        account_id=acct.id,
        contact_id=contact.id,
        title="Req 1",
        description="Build API",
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
        deal_id=deal.id,
        account_id=acct.id,
        contact_id=contact.id,
        estimate_number=f"EST-{uuid.uuid4().hex[:5]}",
        title="API Build",
        billing_type="Fixed Price",
        subtotal=Decimal("50000"),
        tax_amount=Decimal("9000"),
        total_amount=Decimal("59000"),
        status="Accepted",
    )
    db_session.add(est)
    db_session.commit()

    c1 = on_software_estimate_accepted(db_session, tenant.id, est, actor_user_id=user.id)
    c2 = on_software_estimate_accepted(db_session, tenant.id, est, actor_user_id=user.id)
    db_session.commit()

    assert c1 is not None and c2 is not None
    assert c1.id == c2.id
    assert c1.status == "Draft"


def test_get_and_patch_industry_config_automation_flags(db_session, sw_client):
    _tenant, _user, _acct, _contact, _deal, _contract, _ms, headers = _seed_sw_tenant(db_session, overrides=None)

    r_get = sw_client.get("/api/v1/industry/config", headers=headers)
    assert r_get.status_code == 200
    assert r_get.json()["settings"]["auto_create_contract_on_estimate_accept"] is False
    assert r_get.json()["settings"]["auto_create_project_on_contract_sign"] is False

    # Non-boolean value must fail with 422
    r_bad = sw_client.patch(
        "/api/v1/industry/config",
        json={"settings": {"auto_create_project_on_contract_sign": "yes"}},
        headers=headers,
    )
    assert r_bad.status_code == 422

    # Valid boolean update
    r_ok = sw_client.patch(
        "/api/v1/industry/config",
        json={
            "settings": {
                "auto_create_contract_on_estimate_accept": True,
                "auto_create_project_on_contract_sign": True,
            }
        },
        headers=headers,
    )
    assert r_ok.status_code == 200

    r_get2 = sw_client.get("/api/v1/industry/config", headers=headers)
    assert r_get2.status_code == 200
    assert r_get2.json()["settings"]["auto_create_contract_on_estimate_accept"] is True
    assert r_get2.json()["settings"]["auto_create_project_on_contract_sign"] is True


import pytest

AUTO_KEYS = (
    "auto_create_contract_on_estimate_accept",
    "auto_create_project_on_contract_sign",
)
BAD_VALUES = ["false", "true", "yes", "no", "0", "1", 0, 1, None, "", [], {}]


@pytest.mark.parametrize("key", AUTO_KEYS)
@pytest.mark.parametrize("bad", BAD_VALUES, ids=lambda v: repr(v))
def test_patch_rejects_non_boolean_automation_flag_and_saves_nothing(db_session, sw_client, key, bad):
    _t, _u, _a, _c, _d, _k, _m, headers = _seed_sw_tenant(db_session, overrides=None)

    # Turn the flag ON first, so a bad request that silently reset it would be visible.
    r_on = sw_client.patch("/api/v1/industry/config", json={"settings": {key: True}}, headers=headers)
    assert r_on.status_code == 200

    r_bad = sw_client.patch("/api/v1/industry/config", json={"settings": {key: bad}}, headers=headers)
    assert r_bad.status_code == 422
    assert key in r_bad.text  # the error names the offending key

    # Nothing was saved: the flag is still exactly True.
    r_get = sw_client.get("/api/v1/industry/config", headers=headers)
    assert r_get.status_code == 200
    assert r_get.json()["settings"][key] is True


@pytest.mark.parametrize("key", AUTO_KEYS)
def test_patch_accepts_true_and_false_for_automation_flag(db_session, sw_client, key):
    _t, _u, _a, _c, _d, _k, _m, headers = _seed_sw_tenant(db_session, overrides=None)
    for value in (True, False):
        r = sw_client.patch("/api/v1/industry/config", json={"settings": {key: value}}, headers=headers)
        assert r.status_code == 200
        r_get = sw_client.get("/api/v1/industry/config", headers=headers)
        assert r_get.json()["settings"][key] is value