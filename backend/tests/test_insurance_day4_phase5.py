"""Tests for Day 4 Phase 5: Insurance KPI Analytics Summary & Customer Portal Day 4 (Renewals & Endorsements)."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.core import dependencies as core_deps
from app.core import industry_modules as core_modules
from app.database.seed_role_permissions import role_permissions as ROLE_PERMISSION_MAP
from app.main import app
from app.models.account import Account
from app.models.contact import Contact
from app.models.customer_portal import CustomerPortalUser
from app.models.industry_pack import IndustryPack
from app.models.insurance import (
    InsClaim,
    InsCommissionLedger,
    InsCustomer,
    InsPlan,
    InsPolicy,
    InsPolicyMember,
    InsPolicyPayment,
    InsProposal,
)
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole
from app.routes import customer_portal as portal_routes
from app.routes import customer_portal_insurance as portal_ins_routes
from app.routes import insurance_day4 as day4_routes


def _ensure_role(db_session, role_name: str) -> Role:
    role = db_session.query(Role).filter(Role.name == role_name).first()
    if not role:
        role = Role(id=uuid.uuid4(), name=role_name)
        db_session.add(role)
        db_session.flush()
    for pname in ROLE_PERMISSION_MAP.get(role_name, []):
        perm = db_session.query(Permission).filter(Permission.name == pname).first()
        if not perm:
            perm = Permission(id=uuid.uuid4(), name=pname, description=pname)
            db_session.add(perm)
            db_session.flush()
        exists = (
            db_session.query(RolePermission)
            .filter(RolePermission.role_id == role.id, RolePermission.permission_id == perm.id)
            .first()
        )
        if not exists:
            db_session.add(RolePermission(role_id=role.id, permission_id=perm.id))
    db_session.flush()
    return role


def _setup_world(db_session):
    pack = db_session.query(IndustryPack).filter(IndustryPack.pack_key == "insurance_agencies").first()
    if not pack:
        pack = IndustryPack(
            id=uuid.uuid4(),
            pack_key="insurance_agencies",
            name="Insurance Agencies",
            description="Insurance Agencies",
            version="1.0.0",
            is_active=True,
            default_config={"enabled_modules": ["leads", "customers", "catalog", "agency_channel"]},
        )
        db_session.add(pack)
        db_session.flush()

    tenant = Tenant(
        id=uuid.uuid4(),
        name="Day4 Phase5 Insurer",
        industry="Insurance Agencies",
        business_type=None,
        status="Active",
    )
    db_session.add(tenant)
    db_session.flush()
    db_session.add(
        TenantIndustryConfig(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            industry_pack_id=pack.id,
            overrides={"enabled_modules": ["leads", "customers", "catalog", "agency_channel"]},
        )
    )

    admin_role = _ensure_role(db_session, "Tenant Admin")
    admin_user = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        email=f"admin-{uuid.uuid4().hex[:6]}@example.com",
        password="h",
        full_name="Admin",
        status="Active",
    )
    db_session.add(admin_user)
    db_session.flush()
    db_session.add(UserRole(user_id=admin_user.id, role_id=admin_role.id))

    plan = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="Gold Floater",
        plan_code=f"GOLD-{uuid.uuid4().hex[:6].upper()}",
        plan_type="family_floater",
        status="active",
        sum_insured_options=[500000],
        tenure_options=[1],
        is_active=True,
    )
    db_session.add(plan)
    db_session.flush()

    def _mk_customer(name: str):
        acct = Account(id=uuid.uuid4(), tenant_id=tenant.id, name=f"{name} HH")
        db_session.add(acct)
        db_session.flush()
        contact = Contact(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            account_id=acct.id,
            full_name=name,
            email=f"{uuid.uuid4().hex[:6]}@example.com",
        )
        db_session.add(contact)
        db_session.flush()
        portal_user = CustomerPortalUser(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            account_id=acct.id,
            contact_id=contact.id,
            email=contact.email,
            password_hash="hashed",
            status="Active",
        )
        db_session.add(portal_user)
        db_session.flush()
        cust = InsCustomer(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            contact_id=contact.id,
            account_id=acct.id,
            full_name=name,
            phone=f"98{uuid.uuid4().int % 100000000:08d}",
            city="Hyderabad",
            state="Telangana",
            city_tier=1,
        )
        db_session.add(cust)
        db_session.flush()
        return portal_user, cust

    portal_a, cust_a = _mk_customer("Ravi Sharma")
    portal_b, _ = _mk_customer("Anita Verma")

    prop_a = InsProposal(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        proposal_number=f"INSP-{uuid.uuid4().hex[:8].upper()}",
        customer_id=cust_a.id,
        plan_id=plan.id,
        base_payable=Decimal("20000.00"),
        loading_percent=Decimal("0.00"),
        loading_amount=Decimal("0.00"),
        final_payable=Decimal("20000.00"),
        underwriting_status="approved",
    )
    prop_uw = InsProposal(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        proposal_number=f"INSP-{uuid.uuid4().hex[:8].upper()}",
        customer_id=cust_a.id,
        plan_id=plan.id,
        base_payable=Decimal("15000.00"),
        loading_percent=Decimal("0.00"),
        loading_amount=Decimal("0.00"),
        final_payable=Decimal("15000.00"),
        underwriting_status="submitted",
    )
    db_session.add_all([prop_a, prop_uw])
    db_session.flush()

    pol_a = InsPolicy(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_number=f"INSPOL-{uuid.uuid4().hex[:8].upper()}",
        proposal_id=prop_a.id,
        customer_id=cust_a.id,
        plan_id=plan.id,
        sum_insured=Decimal("500000.00"),
        remaining_sum_insured=Decimal("500000.00"),
        total_premium=Decimal("20000.00"),
        selected_riders=[{"name": "Room Rent Waiver", "amount": "2000.00"}],
        start_date=date(2026, 1, 1),
        end_date=date(2026, 12, 31),
        free_look_end_date=date(2026, 1, 16),
        grace_period_end_date=date(2027, 1, 30),
        nominee_name="Priya Sharma",
        nominee_relation="spouse",
        status="active",
        payment_status="verified",
    )
    db_session.add(pol_a)
    db_session.flush()

    pm_a = InsPolicyMember(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=pol_a.id,
        full_name="Ravi Sharma",
        relation="self",
        dob=date(1990, 4, 15),
        conditions_snapshot=[],
    )
    pay_a = InsPolicyPayment(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=pol_a.id,
        amount=Decimal("20000.00"),
        payment_mode="upi",
        reference_number="UPI-KPI-1",
        verification_status="verified",
    )
    db_session.add_all([pm_a, pay_a])
    db_session.flush()

    db_session.add(
        InsCommissionLedger(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            policy_id=pol_a.id,
            payment_id=pay_a.id,
            commission_type="new",
            premium_amount=Decimal("20000.00"),
            commission_percent=Decimal("15.00"),
            commission_amount=Decimal("3000.00"),
            status="pending",
        )
    )
    db_session.add(
        InsClaim(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            claim_number=f"CLM-{uuid.uuid4().hex[:8].upper()}",
            policy_id=pol_a.id,
            policy_member_id=pm_a.id,
            claim_type="reimbursement",
            diagnosis="Fever",
            admission_date=date(2026, 5, 1),
            claimed_amount=Decimal("10000.00"),
            status="submitted",
        )
    )
    db_session.commit()
    return tenant, admin_user, portal_a, portal_b, pol_a


def _staff_client(db_session, tenant_id, user_id):
    def override_db():
        yield db_session

    def override_user():
        return {"tenant_id": str(tenant_id), "user_id": str(user_id), "is_platform_admin": False}

    for mod in (core_deps, core_modules, day4_routes):
        if hasattr(mod, "get_db"):
            app.dependency_overrides[mod.get_db] = override_db
    app.dependency_overrides[core_deps.require_active_user] = override_user
    return TestClient(app)


def _portal_client(db_session, portal_user: CustomerPortalUser):
    def override_db():
        yield db_session

    def override_portal():
        return {
            "portal_user_id": str(portal_user.id),
            "tenant_id": str(portal_user.tenant_id),
            "contact_id": str(portal_user.contact_id),
            "email": portal_user.email,
        }

    for mod in (core_deps, core_modules, portal_ins_routes):
        if hasattr(mod, "get_db"):
            app.dependency_overrides[mod.get_db] = override_db
    app.dependency_overrides[portal_routes.require_portal_user] = override_portal
    return TestClient(app)


def test_day4_kpi_summary_and_portal_renewals_endorsements(db_session):
    tenant, admin_user, portal_a, portal_b, pol_a = _setup_world(db_session)
    try:
        # 1. Customer A views renewals due & submits an endorsement
        client_a = _portal_client(db_session, portal_a)
        r_ren = client_a.get("/api/v1/customer-portal/insurance/renewals-due?days=30&as_of=2026-12-20")
        assert r_ren.status_code == 200, r_ren.text
        assert len(r_ren.json()) == 1
        assert r_ren.json()[0]["policy_id"] == str(pol_a.id)

        r_end = client_a.post(
            f"/api/v1/customer-portal/insurance/policies/{pol_a.id}/endorsements",
            json={
                "endorsement_type": "update_nominee",
                "request_data": {"nominee_name": "Arjun Sharma", "nominee_relation": "son"},
            },
        )
        assert r_end.status_code == 201, r_end.text
        assert len(client_a.get("/api/v1/customer-portal/insurance/endorsements").json()) == 1

        # 2. Customer B cannot see or endorse Customer A's policy
        client_b = _portal_client(db_session, portal_b)
        assert len(client_b.get("/api/v1/customer-portal/insurance/renewals-due?days=30&as_of=2026-12-20").json()) == 0
        assert len(client_b.get("/api/v1/customer-portal/insurance/endorsements").json()) == 0
        assert (
            client_b.post(
                f"/api/v1/customer-portal/insurance/policies/{pol_a.id}/endorsements",
                json={
                    "endorsement_type": "update_nominee",
                    "request_data": {"nominee_name": "Hacker", "nominee_relation": "son"},
                },
            ).status_code
            == 404
        )

        # 3. Staff KPI Analytics Summary
        staff = _staff_client(db_session, tenant.id, admin_user.id)
        r_kpi = staff.get("/api/v1/insurance/analytics/summary?as_of=2026-12-20")
        assert r_kpi.status_code == 200, r_kpi.text
        kpi = r_kpi.json()
        assert kpi["active_policies"] == 1
        assert kpi["pending_payment_policies"] == 0
        assert Decimal(str(kpi["total_gwp_collected"])) == Decimal("20000.00")
        assert kpi["pending_underwriting"] == 1
        assert kpi["open_claims"] == 1
        assert Decimal(str(kpi["settled_claims_amount"])) == Decimal("0.00")
        assert kpi["renewals_due_30_days"] == 1
        assert Decimal(str(kpi["commissions_pending_amount"])) == Decimal("3000.00")
        assert Decimal(str(kpi["commissions_paid_amount"])) == Decimal("0.00")
        assert kpi["pending_endorsements"] == 1
    finally:
        app.dependency_overrides.clear()
