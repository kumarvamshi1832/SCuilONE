"""Tests for Day 4 Phase 3: Policy Renewals, 30-day Grace Period, Cumulative Bonus (NCB) & waiting-period continuity."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.core import dependencies as core_deps
from app.core import industry_modules as core_modules
from app.database.seed_role_permissions import role_permissions as ROLE_PERMISSION_MAP
from app.main import app
from app.models.industry_pack import IndustryPack
from app.models.insurance import (
    InsClaim,
    InsCustomer,
    InsMember,
    InsPlan,
    InsPolicy,
    InsPolicyMember,
    InsPremiumRate,
    InsProposal,
)
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole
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


def _setup_renewal_world(db_session):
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
        name="Renewal Insurer",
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
        name="Silver Health Plan",
        plan_code=f"SIL-{uuid.uuid4().hex[:6].upper()}",
        plan_type="individual",
        status="active",
        sum_insured_options=[500000],
        tenure_options=[1],
        gst_percent=Decimal("18.00"),
        initial_waiting_days=30,
        ped_waiting_months=36,
        specific_disease_waiting_months=24,
        is_active=True,
    )
    db_session.add(plan)
    db_session.flush()

    # Age-band rate for renewal repricing: age 35-45 -> 12,000 base (+18% GST = 14,160)
    db_session.add(
        InsPremiumRate(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            plan_id=plan.id,
            age_min=35,
            age_max=45,
            city_tier=1,
            sum_insured=Decimal("500000.00"),
            tenure_years=1,
            base_premium=Decimal("12000.00"),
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

    member = InsMember(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        customer_id=cust.id,
        full_name="Ravi Sharma",
        relation="self",
        dob=date(1990, 4, 15),
        gender="male",
    )
    db_session.add(member)
    db_session.flush()

    def _mk_active_policy(start_dt: date, end_dt: date):
        prop = InsProposal(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            proposal_number=f"INSP-{uuid.uuid4().hex[:8].upper()}",
            customer_id=cust.id,
            plan_id=plan.id,
            base_payable=Decimal("10000.00"),
            loading_percent=Decimal("0.00"),
            loading_amount=Decimal("0.00"),
            final_payable=Decimal("10000.00"),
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
            sum_insured=Decimal("500000.00"),
            remaining_sum_insured=Decimal("500000.00"),
            total_premium=Decimal("10000.00"),
            initial_waiting_days=30,
            ped_waiting_months=36,
            specific_disease_waiting_months=24,
            start_date=start_dt,
            end_date=end_dt,
            free_look_end_date=start_dt + timedelta(days=15),
            grace_period_end_date=end_dt + timedelta(days=30),
            nominee_name="Priya Sharma",
            nominee_relation="spouse",
            status="active",
            payment_status="verified",
        )
        db_session.add(pol)
        db_session.flush()
        pm = InsPolicyMember(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            policy_id=pol.id,
            member_id=member.id,
            full_name=member.full_name,
            relation=member.relation,
            dob=member.dob,
            gender=member.gender,
            conditions_snapshot=[],
        )
        db_session.add(pm)
        db_session.flush()
        return pol, pm

    pol_clean, _ = _mk_active_policy(date(2026, 1, 1), date(2026, 12, 31))
    pol_claimed, pm_claimed = _mk_active_policy(date(2026, 1, 1), date(2026, 12, 31))
    pol_lapsed, _ = _mk_active_policy(date(2025, 1, 1), date(2025, 12, 31))

    # Add a settled claim on pol_claimed so it should NOT earn NCB
    db_session.add(
        InsClaim(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            claim_number=f"CLM-{uuid.uuid4().hex[:8].upper()}",
            policy_id=pol_claimed.id,
            policy_member_id=pm_claimed.id,
            claim_type="reimbursement",
            diagnosis="Viral Fever",
            admission_date=date(2026, 6, 1),
            claimed_amount=Decimal("25000.00"),
            approved_amount=Decimal("25000.00"),
            settled_amount=Decimal("25000.00"),
            status="settled",
        )
    )
    db_session.commit()
    return tenant, admin_user, pol_clean, pol_claimed, pol_lapsed


def _staff_client(db_session, tenant_id, user_id):
    def override_db():
        yield db_session

    def override_user():
        return {"tenant_id": str(tenant_id), "user_id": str(user_id), "is_platform_admin": False}

    for mod in (core_deps, core_modules, policy_routes):
        if hasattr(mod, "get_db"):
            app.dependency_overrides[mod.get_db] = override_db
    app.dependency_overrides[core_deps.require_active_user] = override_user
    return TestClient(app)


def test_renewals_due_ncb_waiting_continuity_and_lapse(db_session):
    tenant, admin_user, pol_clean, pol_claimed, pol_lapsed = _setup_renewal_world(db_session)
    try:
        client = _staff_client(db_session, tenant.id, admin_user.id)

        # 1. Renewals-due as of 2026-12-20 with 30-day window -> returns pol_clean & pol_claimed (not pol_lapsed)
        r_due = client.get("/api/v1/insurance/policies/renewals-due?days=30&as_of=2026-12-20")
        assert r_due.status_code == 200, r_due.text
        due_ids = {item["policy_id"] for item in r_due.json()["items"]}
        assert str(pol_clean.id) in due_ids
        assert str(pol_claimed.id) in due_ids
        assert str(pol_lapsed.id) not in due_ids

        # 2. Claim-free renewal -> +10% NCB (500k -> 550k), repriced to 12,000 + 18% GST = 14,160, waiting periods carried forward
        r_ren1 = client.post(
            f"/api/v1/insurance/policies/{pol_clean.id}/renew",
            json={"renewal_date": "2026-12-28", "tenure_years": 1},
        )
        assert r_ren1.status_code == 201, r_ren1.text
        d1 = r_ren1.json()
        assert d1["renewal_of_policy_id"] == str(pol_clean.id)
        assert Decimal(str(d1["cumulative_bonus_percent"])) == Decimal("10.00")
        assert Decimal(str(d1["sum_insured"])) == Decimal("550000.00")
        assert Decimal(str(d1["total_premium"])) == Decimal("14160.00")
        assert d1["initial_waiting_days"] == 0
        assert d1["ped_waiting_months"] == 24
        assert d1["specific_disease_waiting_months"] == 12
        assert d1["start_date"] == "2027-01-01"
        assert d1["grace_period_end_date"] == "2028-01-30"

        # 3. Duplicate renewal blocked with 409
        r_dup = client.post(
            f"/api/v1/insurance/policies/{pol_clean.id}/renew",
            json={"renewal_date": "2026-12-29"},
        )
        assert r_dup.status_code == 409

        # 4. Claimed policy renewed inside grace period (2027-01-10) -> NO NCB increase (stays 0%, 500k SI)
        r_ren2 = client.post(
            f"/api/v1/insurance/policies/{pol_claimed.id}/renew",
            json={"renewal_date": "2027-01-10", "tenure_years": 1},
        )
        assert r_ren2.status_code == 201, r_ren2.text
        d2 = r_ren2.json()
        assert Decimal(str(d2["cumulative_bonus_percent"])) == Decimal("0.00")
        assert Decimal(str(d2["sum_insured"])) == Decimal("500000.00")
        assert d2["start_date"] == "2027-01-10"

        # 5. Lapsed policy (>30 days past end_date) -> 400 and marked 'lapsed'
        r_lap = client.post(
            f"/api/v1/insurance/policies/{pol_lapsed.id}/renew",
            json={"renewal_date": "2026-03-01"},
        )
        assert r_lap.status_code == 400
        db_session.refresh(pol_lapsed)
        assert pol_lapsed.status == "lapsed"
    finally:
        app.dependency_overrides.clear()
