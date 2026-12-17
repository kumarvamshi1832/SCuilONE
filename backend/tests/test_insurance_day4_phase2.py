"""Tests for Day 4 Phase 2: Rider-to-Policy snapshot, Room Rent Waiver in claim rules, and missing room-rent warning."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.core import dependencies as core_deps
from app.core import industry_modules as core_modules
from app.core.timeutils import utcnow_naive
from app.database.seed_role_permissions import role_permissions as ROLE_PERMISSION_MAP
from app.main import app
from app.models.industry_pack import IndustryPack
from app.models.insurance import (
    InsCustomer,
    InsMember,
    InsPlan,
    InsPlanRequirement,
    InsPlanSuggestion,
)
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole
from app.routes import insurance_claims as claim_routes
from app.routes import insurance_policies as policy_routes
from app.routes import insurance_proposals as proposal_routes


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
        name="Day4 Phase2 Insurer",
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
        name="Gold Health Plan",
        plan_code=f"GOLD-{uuid.uuid4().hex[:6].upper()}",
        plan_type="individual",
        status="active",
        sum_insured_options=[500000],
        tenure_options=[1],
        room_rent_cap_percent=Decimal("1.00"),  # 5,000/day cap on 5L SI
        proportionate_deduction=True,
        copay_percent=Decimal("0.00"),
        initial_waiting_days=30,
        ped_waiting_months=36,
        specific_disease_waiting_months=24,
        is_active=True,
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
    db_session.add_all([plan, cust])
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
    db_session.commit()
    return tenant, admin_user, plan, cust, member


def _staff_client(db_session, tenant_id, user_id):
    def override_db():
        yield db_session

    def override_user():
        return {"tenant_id": str(tenant_id), "user_id": str(user_id), "is_platform_admin": False}

    for mod in (core_deps, core_modules, proposal_routes, policy_routes, claim_routes):
        if hasattr(mod, "get_db"):
            app.dependency_overrides[mod.get_db] = override_db
    app.dependency_overrides[core_deps.require_active_user] = override_user
    return TestClient(app)


def _issue_active_policy_with_riders(db_session, client, tenant, admin_user, plan, cust, member, riders_list):
    req = InsPlanRequirement(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        customer_id=cust.id,
        plan_type="individual",
        sum_insured_wanted=Decimal("500000.00"),
        tenure_years=1,
        city_tier=1,
        member_ids=[str(member.id)],
        status="quoted",
    )
    db_session.add(req)
    db_session.flush()

    sugg = InsPlanSuggestion(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        requirement_id=req.id,
        plan_id=plan.id,
        suggested_by_user_id=admin_user.id,
        estimated_base_premium=Decimal("20000.00"),
        riders_total=Decimal("2000.00") if riders_list else Decimal("0.00"),
        floater_discount=Decimal("0.00"),
        gst_amount=Decimal("3960.00") if riders_list else Decimal("3600.00"),
        total_payable=Decimal("25960.00") if riders_list else Decimal("23600.00"),
        breakdown_json={"sum_insured": "500000.00", "tenure_years": 1, "riders": riders_list},
        customer_decision="interested",
        valid_until=utcnow_naive() + timedelta(days=30),
    )
    db_session.add(sugg)
    db_session.commit()

    r_prop = client.post(
        "/api/v1/insurance/proposals",
        json={"suggestion_id": str(sugg.id), "form_data": {}, "medical_declaration": {}},
    )
    assert r_prop.status_code == 201, r_prop.text
    prop_data = r_prop.json()
    assert prop_data["selected_riders"] == riders_list

    prop_id = prop_data["id"]
    assert client.post(f"/api/v1/insurance/proposals/{prop_id}/submit").status_code == 200
    assert (
        client.post(
            f"/api/v1/insurance/underwriting/{prop_id}/decide",
            json={"decision": "approved", "loading_percent": 0.00},
        ).status_code
        == 200
    )

    r_pol = client.post(
        "/api/v1/insurance/policies/issue",
        json={
            "proposal_id": prop_id,
            "start_date": "2026-01-01",
            "nominee_name": "Priya Sharma",
            "nominee_relation": "spouse",
        },
    )
    assert r_pol.status_code == 201, r_pol.text
    pol_data = r_pol.json()
    assert pol_data["selected_riders"] == riders_list
    policy_id = pol_data["id"]
    pm_id = pol_data["members"][0]["id"]

    r_pay = client.post(
        f"/api/v1/insurance/policies/{policy_id}/payments",
        json={
            "amount": float(pol_data["total_premium"]),
            "payment_mode": "upi",
            "reference_number": f"UTR-{uuid.uuid4().hex[:6]}",
        },
    )
    assert r_pay.status_code == 201, r_pay.text
    pay_id = r_pay.json()["id"]
    assert (
        client.post(
            f"/api/v1/insurance/policies/{policy_id}/payments/{pay_id}/verify",
            json={"decision": "verified"},
        ).status_code
        == 200
    )
    return policy_id, pm_id


def test_rider_waiver_and_missing_room_rent_warning(db_session):
    tenant, admin_user, plan, cust, member = _setup_world(db_session)
    try:
        client = _staff_client(db_session, tenant.id, admin_user.id)

        # Case A: WITH Room Rent Waiver rider -> 20k/day room on 5k/day cap still pays 100,000
        waiver_riders = [
            {
                "rider_id": str(uuid.uuid4()),
                "name": "Room Rent Waiver",
                "premium_type": "fixed",
                "premium_value": "2000.00",
                "is_mandatory": False,
                "amount": "2000.00",
            }
        ]
        pol_w, pm_w = _issue_active_policy_with_riders(db_session, client, tenant, admin_user, plan, cust, member, waiver_riders)
        r_w = client.post(
            "/api/v1/insurance/claims/rule-preview",
            json={
                "policy_id": pol_w,
                "policy_member_id": pm_w,
                "claim_type": "reimbursement",
                "diagnosis": "Viral Fever",
                "admission_date": "2026-06-01",
                "discharge_date": "2026-06-03",
                "room_rent_per_day": 20000,
                "claimed_amount": 100000,
            },
        )
        assert r_w.status_code == 200, r_w.text
        jw = r_w.json()
        assert Decimal(str(jw["recommended_payable"])) == Decimal("100000.00")
        assert jw["breakdown"]["room_rent_waiver_applied"] is True
        assert jw["breakdown"]["room_rent_missing_warning"] is False

        # Case B: WITHOUT rider -> 20k/day room gets 25% proportionate payout (25,000)
        pol_b, pm_b = _issue_active_policy_with_riders(db_session, client, tenant, admin_user, plan, cust, member, [])
        r_b = client.post(
            "/api/v1/insurance/claims/rule-preview",
            json={
                "policy_id": pol_b,
                "policy_member_id": pm_b,
                "claim_type": "reimbursement",
                "diagnosis": "Viral Fever",
                "admission_date": "2026-06-01",
                "discharge_date": "2026-06-03",
                "room_rent_per_day": 20000,
                "claimed_amount": 100000,
            },
        )
        assert r_b.status_code == 200, r_b.text
        jb = r_b.json()
        assert Decimal(str(jb["recommended_payable"])) == Decimal("25000.00")
        assert jb["breakdown"]["room_rent_waiver_applied"] is False

        # Case C: WITHOUT rider and room_rent_per_day omitted -> warning flag set, non-blocking
        r_miss = client.post(
            "/api/v1/insurance/claims/rule-preview",
            json={
                "policy_id": pol_b,
                "policy_member_id": pm_b,
                "claim_type": "reimbursement",
                "diagnosis": "Viral Fever",
                "admission_date": "2026-06-01",
                "discharge_date": "2026-06-03",
                "claimed_amount": 80000,
            },
        )
        assert r_miss.status_code == 200, r_miss.text
        jm = r_miss.json()
        assert jm["breakdown"]["room_rent_missing_warning"] is True
        assert len(jm["breakdown"]["warnings"]) == 1
        assert Decimal(str(jm["recommended_payable"])) == Decimal("80000.00")
    finally:
        app.dependency_overrides.clear()
