"""Tests for POST /api/v1/auth/unified-login (staff + customer portal routing & switcher)."""

import uuid

import pytest
from fastapi.testclient import TestClient

from app.core import dependencies as core_deps
from app.core.security import hash_password
from app.main import app
from app.models.account import Account
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.user import User
from app.models.user_role import UserRole
from app.routes import auth as auth_route
from app.routes import customer_portal as portal_route


@pytest.fixture(scope="function")
def unified_auth_client(db_session):
    def _override_db():
        yield db_session

    prev = dict(app.dependency_overrides)
    app.dependency_overrides[core_deps.get_db] = _override_db
    app.dependency_overrides[auth_route.get_db] = _override_db
    app.dependency_overrides[portal_route.get_db] = _override_db
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)


def _seed_dual_accounts(db_session, *, same_password: bool):
    shared_email = f"dual.{uuid.uuid4().hex[:6]}@example.com"
    t_sw = Tenant(
        id=uuid.uuid4(),
        name="Acme Software Pvt Ltd",
        industry="software",
        status="Active",
    )
    t_re = Tenant(
        id=uuid.uuid4(),
        name="Prestige Real Estate",
        industry="real_estate",
        status="Active",
    )
    role = Role(id=uuid.uuid4(), name=f"Staff_{uuid.uuid4().hex[:6]}")
    db_session.add_all([t_sw, t_re, role])
    db_session.flush()

    staff_pw = "SamePass@123!" if same_password else "StaffOnly@123!"
    cust_pw = "SamePass@123!" if same_password else "CustOnly@123!"

    staff_user = User(
        id=uuid.uuid4(),
        tenant_id=t_sw.id,
        full_name="Rahul Sharma",
        email=shared_email,
        password=hash_password(staff_pw),
        status="Active",
        must_change_password=False,
        profile_completed=True,
    )
    acct = Account(
        id=uuid.uuid4(),
        tenant_id=t_re.id,
        name="Rahul Home Buyer",
    )
    db_session.add_all([staff_user, acct])
    db_session.flush()

    db_session.add(UserRole(user_id=staff_user.id, role_id=role.id))
    contact = Contact(
        id=uuid.uuid4(),
        tenant_id=t_re.id,
        account_id=acct.id,
        full_name="Rahul Sharma",
        email=shared_email,
    )
    db_session.add(contact)
    db_session.flush()

    portal_user = CustomerPortalUser(
        id=uuid.uuid4(),
        tenant_id=t_re.id,
        account_id=acct.id,
        contact_id=contact.id,
        email=shared_email,
        password_hash=hash_password(cust_pw),
        status="Active",
    )
    db_session.add(portal_user)
    db_session.commit()
    return {
        "email": shared_email,
        "staff_pw": staff_pw,
        "cust_pw": cust_pw,
        "t_sw": t_sw,
        "t_re": t_re,
        "staff_user": staff_user,
        "portal_user": portal_user,
    }


def test_unified_login_different_passwords_routes_directly(unified_auth_client, db_session):
    ctx = _seed_dual_accounts(db_session, same_password=False)

    # 1. Staff password -> routes directly to Staff Dashboard
    r_staff = unified_auth_client.post(
        "/api/v1/auth/unified-login",
        json={"email": ctx["email"], "password": ctx["staff_pw"]},
    )
    assert r_staff.status_code == 200, r_staff.text
    body_s = r_staff.json()
    assert body_s["requires_selection"] is False
    assert body_s["account_type"] == "staff"
    assert body_s["dashboard"] == "Staff Dashboard"
    assert body_s["tenant"]["id"] == str(ctx["t_sw"].id)
    assert body_s["mfa_token"]

    # 2. Customer password -> routes directly to Customer Portal
    r_cust = unified_auth_client.post(
        "/api/v1/auth/unified-login",
        json={"email": ctx["email"], "password": ctx["cust_pw"]},
    )
    assert r_cust.status_code == 200, r_cust.text
    body_c = r_cust.json()
    assert body_c["requires_selection"] is False
    assert body_c["account_type"] == "customer"
    assert body_c["dashboard"] == "Customer Portal"
    assert body_c["tenant"]["id"] == str(ctx["t_re"].id)
    assert body_c["access_token"]
    assert body_c["refresh_token"]

    # 3. Wrong password -> 401
    r_bad = unified_auth_client.post(
        "/api/v1/auth/unified-login",
        json={"email": ctx["email"], "password": "WrongPassword!"},
    )
    assert r_bad.status_code == 401


def test_unified_login_same_password_returns_switcher_and_resolves(unified_auth_client, db_session):
    ctx = _seed_dual_accounts(db_session, same_password=True)

    # 1. Initial login with shared password -> returns switcher options
    r_pick = unified_auth_client.post(
        "/api/v1/auth/unified-login",
        json={"email": ctx["email"], "password": ctx["staff_pw"]},
    )
    assert r_pick.status_code == 200, r_pick.text
    body = r_pick.json()
    assert body["requires_selection"] is True
    types = {opt["account_type"] for opt in body["options"]}
    assert types == {"staff", "customer"}

    # 2. User chooses Staff Dashboard
    r_staff = unified_auth_client.post(
        "/api/v1/auth/unified-login",
        json={
            "email": ctx["email"],
            "password": ctx["staff_pw"],
            "account_type": "staff",
            "tenant_id": str(ctx["t_sw"].id),
        },
    )
    assert r_staff.status_code == 200, r_staff.text
    assert r_staff.json()["account_type"] == "staff"
    assert r_staff.json()["mfa_token"]

    # 3. User chooses Customer Portal
    r_cust = unified_auth_client.post(
        "/api/v1/auth/unified-login",
        json={
            "email": ctx["email"],
            "password": ctx["staff_pw"],
            "account_type": "customer",
            "tenant_id": str(ctx["t_re"].id),
        },
    )
    assert r_cust.status_code == 200, r_cust.text
    assert r_cust.json()["account_type"] == "customer"
    assert r_cust.json()["access_token"]
