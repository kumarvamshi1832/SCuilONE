"""Phase 4 tests: Discount approval workflow on Software Estimates.

Tests: under-limit sends directly, mid-level requires manager, high-level requires director,
self-approval blocked (403), edit after approval invalidates and requires re-approval,
pending list for approver, and empty rules = legacy direct-send behavior.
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
from app.models.industry_pack import IndustryPack
from app.models.permission import Permission
from app.models.refresh_session import RefreshSession
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.software_requirement import SoftwareRequirement
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole


@pytest.fixture()
def disc_client(db_session):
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


def _make_user_with_perms(db, tenant_id, name: str, role_name: str, perm_names: list[str]):
    user = User(
        id=uuid.uuid4(), tenant_id=tenant_id, full_name=name,
        email=f"{role_name.lower().replace(' ', '')}-{uuid.uuid4().hex[:5]}@example.com",
        password=hash_password("Pass@12345"), status="Active",
    )
    db.add(user)
    db.flush()

    role = db.query(Role).filter(Role.name == role_name).first()
    if not role:
        role = Role(id=uuid.uuid4(), name=role_name)
        db.add(role)
        db.flush()
    db.add(UserRole(user_id=user.id, role_id=role.id))

    for pname in perm_names:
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
            family_id=sid, user_id=user.id, tenant_id=tenant_id,
            token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=2), revoked=False,
        )
    )
    db.flush()
    tok = create_access_token({
        "user_id": str(user.id), "tenant_id": str(tenant_id), "email": user.email,
        "mfa_verified": True, "token_type": "access", "sid": str(sid),
    })
    return user, {"Authorization": f"Bearer {tok}"}


def _seed_discount_world(db, rules: list[dict]):
    tenant = Tenant(id=uuid.uuid4(), name="Disc Co", industry="Software Services", status="Active")
    db.add(tenant)
    db.flush()

    pack = db.query(IndustryPack).filter(IndustryPack.pack_key == "software").first()
    if not pack:
        pack = IndustryPack(
            id=uuid.uuid4(), pack_key="software", name="Software Services", description="Pack",
            version="1.0.0", is_active=True,
            default_config={"enabled_modules": ["software_requirements", "software_estimates"]},
        )
        db.add(pack)
        db.flush()

    db.add(
        TenantIndustryConfig(
            id=uuid.uuid4(), tenant_id=tenant.id, industry_pack_id=pack.id,
            overrides={
                "enabled_modules": ["software_requirements", "software_estimates"],
                "settings": {"discount_approval_rules": rules},
            },
        )
    )

    rep, rep_hdr = _make_user_with_perms(
        db, tenant.id, "Sales Rep", "Sales Rep Disc",
        ["software_estimate.create", "software_estimate.view", "software_estimate.update", "software_estimates.approve_discount_manager"],
    )
    mgr, mgr_hdr = _make_user_with_perms(
        db, tenant.id, "Sales Manager", "Manager Disc",
        ["software_estimate.view", "software_estimates.approve_discount_manager"],
    )
    director, dir_hdr = _make_user_with_perms(
        db, tenant.id, "Sales Director", "Director Disc",
        ["software_estimate.view", "software_estimates.approve_discount_director"],
    )

    acct = Account(id=uuid.uuid4(), tenant_id=tenant.id, created_by=rep.id, name="Buyer Co", status="Active")
    db.add(acct)
    db.flush()
    contact = Contact(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=rep.id, account_id=acct.id,
        full_name="Buyer", email=f"db-{uuid.uuid4().hex[:5]}@example.com",
    )
    db.add(contact)
    db.flush()
    req = SoftwareRequirement(
        id=uuid.uuid4(), tenant_id=tenant.id, created_by=rep.id, account_id=acct.id, contact_id=contact.id,
        title="App Req", description="Desc", software_type="Web Application", currency="INR", priority="High", status="Approved",
    )
    db.add(req)
    db.commit()
    return tenant, req, rep_hdr, mgr_hdr, dir_hdr


def _create_est(client, headers, req_id, *, discount_amount="0", item_discount_pct="0"):
    r = client.post(
        "/api/v1/software-estimates/",
        json={
            "software_requirement_id": str(req_id),
            "title": "Discounted Estimate",
            "billing_type": "Fixed Price",
            "discount_amount": discount_amount,
            "items": [
                {
                    "item_name": "Build",
                    "quantity": "1",
                    "unit_price": "100000",
                    "discount_percent": item_discount_pct,
                }
            ],
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text
    return r.json()


def test_discount_approval_tiers_self_approval_block_and_edit_invalidation(db_session, disc_client):
    rules = [
        {"max_percent": 10, "approver_permission": None},
        {"max_percent": 20, "approver_permission": "software_estimates.approve_discount_manager"},
        {"max_percent": 100, "approver_permission": "software_estimates.approve_discount_director"},
    ]
    _tenant, req, rep_hdr, mgr_hdr, dir_hdr = _seed_discount_world(db_session, rules)

    # 1. Under limit (8%): sends directly without approval
    est_low = _create_est(disc_client, rep_hdr, req.id, discount_amount="8000")
    assert disc_client.put(f"/api/v1/software-estimates/{est_low['id']}", json={"status": "Sent", "expiry_date": "2027-12-31"}, headers=rep_hdr).status_code == 200

    # 2. Mid-level (15% = 5% item + 10k header): blocked until manager approves
    est_mid = _create_est(disc_client, rep_hdr, req.id, discount_amount="10000", item_discount_pct="5")
    r_blocked = disc_client.put(f"/api/v1/software-estimates/{est_mid['id']}", json={"status": "Sent", "expiry_date": "2027-12-31"}, headers=rep_hdr)
    assert r_blocked.status_code == 409

    # Request approval
    r_req = disc_client.post(f"/api/v1/software-estimates/{est_mid['id']}/discount-approvals/request", headers=rep_hdr)
    assert r_req.status_code == 201, r_req.text
    app_id = r_req.json()["id"]
    assert r_req.json()["required_level"] == "software_estimates.approve_discount_manager"

    # Self-approval blocked even though rep has manager permission (403)
    assert disc_client.post(
        f"/api/v1/software-estimates/{est_mid['id']}/discount-approvals/{app_id}/approve",
        headers=rep_hdr,
    ).status_code == 403

    # Manager sees it in pending list and approves
    r_pend = disc_client.get("/api/v1/software-estimates/discount-approvals/pending", headers=mgr_hdr)
    assert r_pend.status_code == 200
    assert any(item["id"] == app_id for item in r_pend.json()["items"])

    r_app = disc_client.post(
        f"/api/v1/software-estimates/{est_mid['id']}/discount-approvals/{app_id}/approve",
        json={"comment": "Approved by manager"},
        headers=mgr_hdr,
    )
    assert r_app.status_code == 200 and r_app.json()["status"] == "Approved"

    # Editing discount after approval invalidates approval -> Draft->Sent is blocked again
    assert disc_client.put(
        f"/api/v1/software-estimates/{est_mid['id']}",
        json={"discount_amount": "12000"},
        headers=rep_hdr,
    ).status_code == 200
    assert disc_client.put(
        f"/api/v1/software-estimates/{est_mid['id']}",
        json={"status": "Sent", "expiry_date": "2027-12-31"},
        headers=rep_hdr,
    ).status_code == 409

    # 3. High-level (30%): manager cannot approve (403), director approves -> sends cleanly
    est_hi = _create_est(disc_client, rep_hdr, req.id, discount_amount="30000")
    r_req_hi = disc_client.post(f"/api/v1/software-estimates/{est_hi['id']}/discount-approvals/request", headers=rep_hdr)
    assert r_req_hi.status_code == 201
    hi_id = r_req_hi.json()["id"]
    assert r_req_hi.json()["required_level"] == "software_estimates.approve_discount_director"

    assert disc_client.post(
        f"/api/v1/software-estimates/{est_hi['id']}/discount-approvals/{hi_id}/approve",
        headers=mgr_hdr,
    ).status_code == 403
    assert disc_client.post(
        f"/api/v1/software-estimates/{est_hi['id']}/discount-approvals/{hi_id}/approve",
        headers=dir_hdr,
    ).status_code == 200
    assert disc_client.put(
        f"/api/v1/software-estimates/{est_hi['id']}",
        json={"status": "Sent", "expiry_date": "2027-12-31"},
        headers=rep_hdr,
    ).status_code == 200


def test_empty_discount_rules_preserves_legacy_direct_send(db_session, disc_client):
    _tenant, req, rep_hdr, _mgr_hdr, _dir_hdr = _seed_discount_world(db_session, rules=[])
    est = _create_est(disc_client, rep_hdr, req.id, discount_amount="50000")
    assert disc_client.put(f"/api/v1/software-estimates/{est['id']}", json={"status": "Sent", "expiry_date": "2027-12-31"}, headers=rep_hdr).status_code == 200
