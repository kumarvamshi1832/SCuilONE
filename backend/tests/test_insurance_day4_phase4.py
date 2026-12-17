"""Tests for Day 4 Phase 4: Auto Commission Ledger & Payouts + Policy Endorsements."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.core import dependencies as core_deps
from app.core import industry_modules as core_modules
from app.database.seed_role_permissions import role_permissions as ROLE_PERMISSION_MAP
from app.main import app
from app.models.agency import Agency, CompanyAgencyConnection
from app.models.industry_pack import IndustryPack
from app.models.insurance import (
    InsAgencyPlanCommission,
    InsCustomer,
    InsPlan,
    InsPolicy,
    InsPolicyMember,
    InsProposal,
)
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole
from app.routes import insurance_day4 as day4_routes
from app.routes import insurance_policies as policy_routes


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
        name="Day4 Phase4 Insurer",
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

    agency = Agency(
        id=uuid.uuid4(),
        agency_code=f"AGY-{uuid.uuid4().hex[:6].upper()}",
        legal_name="Shield Partners Pvt Ltd",
        display_name="Shield Partners",
        primary_contact_name="Kiran",
        verified_email=f"kiran-{uuid.uuid4().hex[:4]}@partners.local",
        verified_phone="9876543210",
        status="Active",
    )
    db_session.add(agency)
    db_session.flush()

    conn = CompanyAgencyConnection(
        id=uuid.uuid4(),
        company_tenant_id=tenant.id,
        agency_id=agency.id,
        initiated_by="company",
        status="Active",
    )
    db_session.add(conn)
    db_session.flush()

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

    db_session.add(
        InsAgencyPlanCommission(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            company_agency_connection_id=conn.id,
            plan_id=plan.id,
            first_year_percent=Decimal("15.00"),
            renewal_percent=Decimal("10.00"),
            effective_from=date(2026, 1, 1),
            is_active=True,
        )
    )

    cust = InsCustomer(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="Ravi Sharma",
        phone=f"98{uuid.uuid4().int % 100000000:08d}",
        city="Hyderabad",
        state="Telangana",
        city_tier=1,
    )
    db_session.add(cust)
    db_session.flush()

    prop = InsProposal(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        proposal_number=f"INSP-{uuid.uuid4().hex[:8].upper()}",
        customer_id=cust.id,
        plan_id=plan.id,
        agency_id=agency.id,
        base_payable=Decimal("20000.00"),
        loading_percent=Decimal("0.00"),
        loading_amount=Decimal("0.00"),
        final_payable=Decimal("20000.00"),
        underwriting_status="approved",
    )
    db_session.add(prop)
    db_session.flush()

    pol = InsPolicy(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_number=f"INSPOL-{uuid.uuid4().hex[:8].upper()}",
        proposal_id=prop.id,
        customer_id=cust.id,
        plan_id=plan.id,
        agency_id=agency.id,
        sum_insured=Decimal("500000.00"),
        remaining_sum_insured=Decimal("500000.00"),
        total_premium=Decimal("20000.00"),
        start_date=date(2026, 1, 1),
        end_date=date(2026, 12, 31),
        free_look_end_date=date(2026, 1, 16),
        grace_period_end_date=date(2027, 1, 30),
        nominee_name="Priya Sharma",
        nominee_relation="spouse",
        status="pending_payment",
        payment_status="pending",
    )
    db_session.add(pol)
    db_session.commit()
    return tenant, admin_user, agency, cust, pol


def _staff_client(db_session, tenant_id, user_id):
    def override_db():
        yield db_session

    def override_user():
        return {"tenant_id": str(tenant_id), "user_id": str(user_id), "is_platform_admin": False}

    for mod in (core_deps, core_modules, policy_routes, day4_routes):
        if hasattr(mod, "get_db"):
            app.dependency_overrides[mod.get_db] = override_db
    app.dependency_overrides[core_deps.require_active_user] = override_user
    return TestClient(app)


def test_commission_ledger_auto_creation_payout_and_endorsements(db_session):
    tenant, admin_user, agency, cust, pol = _setup_world(db_session)
    try:
        client = _staff_client(db_session, tenant.id, admin_user.id)

        # 1. Record & verify payment -> auto-creates 15% commission ledger entry (3,000.00)
        r_pay = client.post(
            f"/api/v1/insurance/policies/{pol.id}/payments",
            json={"amount": 20000.00, "payment_mode": "upi", "reference_number": "UPI-COMM-001"},
        )
        assert r_pay.status_code == 201, r_pay.text
        pay_id = r_pay.json()["id"]

        r_ver = client.post(
            f"/api/v1/insurance/policies/{pol.id}/payments/{pay_id}/verify",
            json={"decision": "verified"},
        )
        assert r_ver.status_code == 200, r_ver.text

        r_led = client.get(f"/api/v1/insurance/commissions/ledger?agency_id={agency.id}")
        assert r_led.status_code == 200, r_led.text
        assert r_led.json()["total"] == 1
        entry = r_led.json()["items"][0]
        ledger_id = entry["id"]
        assert entry["commission_type"] == "new"
        assert Decimal(str(entry["commission_percent"])) == Decimal("15.00")
        assert Decimal(str(entry["premium_amount"])) == Decimal("16949.15")
        assert Decimal(str(entry["commission_amount"])) == Decimal("2542.37")
        assert entry["status"] == "pending"

        # Approve -> Paid (missing UTR blocked with 400)
        assert (
            client.post(
                f"/api/v1/insurance/commissions/ledger/{ledger_id}/payout",
                json={"decision": "approved"},
            ).status_code
            == 200
        )
        assert (
            client.post(
                f"/api/v1/insurance/commissions/ledger/{ledger_id}/payout",
                json={"decision": "paid"},
            ).status_code
            == 400
        )
        r_paid = client.post(
            f"/api/v1/insurance/commissions/ledger/{ledger_id}/payout",
            json={"decision": "paid", "payout_mode": "neft", "payout_reference": "UTR-COMM-99"},
        )
        assert r_paid.status_code == 200, r_paid.text
        assert r_paid.json()["status"] == "paid"
        assert r_paid.json()["paid_at"] is not None

        # 2. Policy Endorsement: update_nominee
        r_e1 = client.post(
            f"/api/v1/insurance/policies/{pol.id}/endorsements",
            json={
                "endorsement_type": "update_nominee",
                "request_data": {"nominee_name": "Arjun Sharma", "nominee_relation": "son", "nominee_phone": "9988776655"},
            },
        )
        assert r_e1.status_code == 201, r_e1.text
        e1_id = r_e1.json()["id"]
        assert (
            client.post(
                f"/api/v1/insurance/endorsements/{e1_id}/decide",
                json={"decision": "approved", "decision_notes": "Nominee updated"},
            ).status_code
            == 200
        )
        db_session.refresh(pol)
        assert pol.nominee_name == "Arjun Sharma"
        assert pol.nominee_relation == "son"

        # 3. Policy Endorsement: add_member with pro-rata premium
        r_e2 = client.post(
            f"/api/v1/insurance/policies/{pol.id}/endorsements",
            json={
                "endorsement_type": "add_member",
                "request_data": {"full_name": "Baby Sharma", "relation": "daughter", "dob": "2026-02-01", "gender": "female"},
                "pro_rata_premium": 2500.00,
            },
        )
        assert r_e2.status_code == 201, r_e2.text
        e2_id = r_e2.json()["id"]
        assert (
            client.post(
                f"/api/v1/insurance/endorsements/{e2_id}/decide",
                json={"decision": "approved"},
            ).status_code
            == 200
        )
        db_session.refresh(pol)
        assert Decimal(str(pol.total_premium)) == Decimal("22500.00")
        assert db_session.query(InsPolicyMember).filter(InsPolicyMember.policy_id == pol.id).count() == 1

        # 4. Policy Endorsement: contact_update
        r_e3 = client.post(
            f"/api/v1/insurance/policies/{pol.id}/endorsements",
            json={
                "endorsement_type": "contact_update",
                "request_data": {"city": "Bengaluru", "state": "Karnataka", "city_tier": 1},
            },
        )
        assert r_e3.status_code == 201, r_e3.text
        e3_id = r_e3.json()["id"]
        assert (
            client.post(
                f"/api/v1/insurance/endorsements/{e3_id}/decide",
                json={"decision": "approved"},
            ).status_code
            == 200
        )
        db_session.refresh(cust)
        assert cust.city == "Bengaluru"
        assert cust.state == "Karnataka"

        r_list = client.get(f"/api/v1/insurance/endorsements?policy_id={pol.id}")
        assert r_list.status_code == 200
        assert r_list.json()["total"] == 3
    finally:
        app.dependency_overrides.clear()
