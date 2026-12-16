"""Tests for Day 3 Phase 4: Deterministic Claim Rule Engine, Cashless & Reimbursement Claims + Timeline."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.core import dependencies as core_deps
from app.core import industry_modules as core_modules
from app.database.seed_role_permissions import role_permissions as ROLE_PERMISSION_MAP
from app.main import app
from app.models.audit_log import AuditLog
from app.models.industry_pack import IndustryPack
from app.models.insurance import (
    InsCustomer,
    InsHospitalNetwork,
    InsMember,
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
from app.routes import insurance_claims as claim_routes


def _ensure_role_with_perms(db_session, role_name: str) -> Role:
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


def _setup_tenant_and_users(db_session, name: str):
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
        name=name,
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

    def _mk_user(role_name: str):
        role = _ensure_role_with_perms(db_session, role_name)
        u = User(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            email=f"{uuid.uuid4().hex[:8]}@example.com",
            password="hashed_password_placeholder",
            full_name=f"{role_name} User",
            status="Active",
        )
        db_session.add(u)
        db_session.flush()
        db_session.add(UserRole(user_id=u.id, role_id=role.id))
        return u

    admin_user = _mk_user("Tenant Admin")
    sales_user = _mk_user("sales_agent")
    db_session.commit()
    return tenant, admin_user, sales_user


def _make_client(db_session, tenant_id, user_id):
    def override_db():
        yield db_session

    def override_user():
        return {"tenant_id": str(tenant_id), "user_id": str(user_id), "is_platform_admin": False}

    app.dependency_overrides[claim_routes.get_db] = override_db
    app.dependency_overrides[core_deps.get_db] = override_db
    app.dependency_overrides[core_modules.get_db] = override_db
    app.dependency_overrides[core_deps.require_active_user] = override_user
    return TestClient(app)


def _seed_active_policy(db_session, tenant_id: uuid.UUID, start_date: date):
    cust = InsCustomer(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        full_name="Ravi Sharma",
        phone="9876543210",
        city="Hyderabad",
        state="Telangana",
        city_tier=1,
    )
    db_session.add(cust)
    db_session.flush()

    member = InsMember(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        customer_id=cust.id,
        full_name="Ravi Sharma",
        relation="self",
        dob=date(1960, 5, 10),  # age >= 60 for copay_from_age=60 tests
        gender="male",
        is_smoker=False,
    )
    db_session.add(member)
    db_session.flush()

    plan = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        name="Gold Family Floater",
        plan_code=f"PLN-{uuid.uuid4().hex[:6].upper()}",
        plan_type="family_floater",
        status="active",
        sum_insured_options=[500000, 1000000],
        tenure_options=[1],
        room_rent_cap_percent=Decimal("1.00"),  # 1% of 500,000 = 5,000/day
        icu_cap_percent=Decimal("2.00"),
        proportionate_deduction=True,
        copay_percent=Decimal("10.00"),
        copay_from_age=60,
        initial_waiting_days=30,
        ped_waiting_months=36,
        specific_disease_waiting_months=24,
        sub_limits={"cataract": 40000},
        exclusions=["cosmetic surgery"],
    )
    db_session.add(plan)
    db_session.flush()

    prop = InsProposal(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        proposal_number=f"INSPROP-{uuid.uuid4().hex[:8].upper()}",
        customer_id=cust.id,
        plan_id=plan.id,
        base_payable=Decimal("20000.00"),
        loading_percent=Decimal("0.00"),
        loading_amount=Decimal("0.00"),
        final_payable=Decimal("20000.00"),
        underwriting_status="approved",
    )
    db_session.add(prop)
    db_session.flush()

    policy = InsPolicy(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        policy_number=f"INSPOL-{uuid.uuid4().hex[:8].upper()}",
        proposal_id=prop.id,
        customer_id=cust.id,
        plan_id=plan.id,
        sum_insured=Decimal("500000.00"),
        remaining_sum_insured=Decimal("500000.00"),
        total_premium=Decimal("20000.00"),
        loading_percent=Decimal("0.00"),
        exclusions=["cosmetic surgery"],
        sub_limits={"cataract": 40000},
        copay_percent=Decimal("10.00"),
        copay_from_age=60,
        room_rent_cap_percent=Decimal("1.00"),
        icu_cap_percent=Decimal("2.00"),
        proportionate_deduction=True,
        initial_waiting_days=30,
        ped_waiting_months=36,
        specific_disease_waiting_months=24,
        start_date=start_date,
        end_date=start_date + timedelta(days=364),
        free_look_end_date=start_date + timedelta(days=14),
        status="active",
        payment_status="verified",
    )
    db_session.add(policy)
    db_session.flush()

    pm = InsPolicyMember(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        policy_id=policy.id,
        member_id=member.id,
        full_name="Ravi Sharma",
        relation="self",
        dob=member.dob,
        gender="male",
        is_smoker=False,
        conditions_snapshot=[],
    )
    db_session.add(pm)

    cashless_hosp = InsHospitalNetwork(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        name="Apollo Jubilee Hills",
        hospital_code=f"HOSP-{uuid.uuid4().hex[:5].upper()}",
        city="Hyderabad",
        state="Telangana",
        is_cashless=True,
        is_active=True,
    )
    non_cashless_hosp = InsHospitalNetwork(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        name="City Clinic",
        hospital_code=f"HOSP-{uuid.uuid4().hex[:5].upper()}",
        city="Hyderabad",
        state="Telangana",
        is_cashless=False,
        is_active=True,
    )
    db_session.add_all([cashless_hosp, non_cashless_hosp])
    db_session.commit()
    return policy, pm, cashless_hosp, non_cashless_hosp


def test_deterministic_claim_rule_engine_all_calculations(db_session):
    tenant, admin_user, _ = _setup_tenant_and_users(db_session, "RuleEngineTenant")
    start_dt = date(2026, 1, 1)
    policy, pm, _, _ = _seed_active_policy(db_session, tenant.id, start_dt)
    client = _make_client(db_session, tenant.id, admin_user.id)

    try:
        # 1. Waiting period + exclusion block
        r_block = client.post(
            "/api/v1/insurance/claims/rule-preview",
            json={
                "policy_id": str(policy.id),
                "policy_member_id": str(pm.id),
                "claim_type": "reimbursement",
                "diagnosis": "Cosmetic Surgery Rhinoplasty",
                "procedure_category": "cosmetic",
                "is_ped_related": True,
                "is_specific_disease": True,
                "admission_date": "2026-01-10",
                "claimed_amount": 50000,
            },
        )
        assert r_block.status_code == 200, r_block.text
        b = r_block.json()
        assert b["eligible"] is False
        assert len(b["blocking_reasons"]) >= 4
        assert Decimal(b["recommended_payable"]) == Decimal("0.00")

        # 2. Proportionate deduction + sub-limit + copay math
        # Eligible room rent = 1% of 500,000 = 5,000/day. Actual = 10,000/day -> 50% ratio.
        # Claimed = 100,000 -> after room rent = 50,000
        # Cataract sub-limit = 40,000 -> after sub-limit = 40,000
        # Member age at 2026-06-01 = 66 >= 60 -> 10% copay = 4,000 -> recommended_payable = 36,000.00
        r_math = client.post(
            "/api/v1/insurance/claims/rule-preview",
            json={
                "policy_id": str(policy.id),
                "policy_member_id": str(pm.id),
                "claim_type": "reimbursement",
                "diagnosis": "Right Eye Cataract",
                "procedure_category": "cataract",
                "is_ped_related": False,
                "is_specific_disease": False,
                "admission_date": "2026-06-01",
                "discharge_date": "2026-06-03",
                "room_rent_per_day": 10000,
                "claimed_amount": 100000,
            },
        )
        assert r_math.status_code == 200, r_math.text
        m = r_math.json()
        assert m["eligible"] is True
        assert Decimal(m["eligible_room_rent_per_day"]) == Decimal("5000.00")
        assert Decimal(m["recommended_payable"]) == Decimal("36000.00")
        assert m["breakdown"]["proportionate_deduction_applied"] is True
        assert m["breakdown"]["copay_applied"] is True
    finally:
        app.dependency_overrides.clear()


def test_cashless_lifecycle_preauth_final_bill_settle_and_timeline(db_session):
    tenant, admin_user, sales_user = _setup_tenant_and_users(db_session, "CashlessTenant")
    start_dt = date(2026, 1, 1)
    policy, pm, cashless_hosp, non_cashless_hosp = _seed_active_policy(db_session, tenant.id, start_dt)

    try:
        sales_client = _make_client(db_session, tenant.id, sales_user.id)

        # Non-cashless hospital rejected
        r_bad_hosp = sales_client.post(
            "/api/v1/insurance/claims/cashless/preauth",
            json={
                "policy_id": str(policy.id),
                "policy_member_id": str(pm.id),
                "hospital_id": str(non_cashless_hosp.id),
                "diagnosis": "Acute Appendicitis",
                "admission_date": "2026-03-01",
                "room_rent_per_day": 4500,
                "preauth_amount": 80000,
            },
        )
        assert r_bad_hosp.status_code == 400

        # Submit cashless preauth
        r_pre = sales_client.post(
            "/api/v1/insurance/claims/cashless/preauth",
            json={
                "policy_id": str(policy.id),
                "policy_member_id": str(pm.id),
                "hospital_id": str(cashless_hosp.id),
                "diagnosis": "Acute Appendicitis",
                "admission_date": "2026-03-01",
                "room_rent_per_day": 4500,
                "preauth_amount": 80000,
                "documents": [{"doc_type": "preauth_form", "file_name": "preauth.pdf", "url": "https://cdn.example.com/preauth.pdf"}],
            },
        )
        assert r_pre.status_code == 201, r_pre.text
        claim_id = r_pre.json()["id"]
        assert r_pre.json()["status"] == "submitted"

        # Approve preauth (admin/adjudicator)
        admin_client = _make_client(db_session, tenant.id, admin_user.id)
        r_pa = admin_client.post(
            f"/api/v1/insurance/claims/{claim_id}/preauth-decision",
            json={"decision": "approve", "approved_amount": 72000},
        )
        assert r_pa.status_code == 200, r_pa.text
        assert r_pa.json()["status"] == "preauth_approved"

        # Submit final bill (Tenant Admin has ins_claim.update)
        r_fb = admin_client.post(
            f"/api/v1/insurance/claims/{claim_id}/final-bill",
            json={
                "discharge_date": "2026-03-04",
                "room_rent_per_day": 4500,
                "claimed_amount": 90000,
                "documents": [{"doc_type": "final_bill", "file_name": "bill.pdf", "url": "https://cdn.example.com/bill.pdf"}],
            },
        )
        assert r_fb.status_code == 200, r_fb.text
        assert r_fb.json()["status"] == "under_review"

        # Adjudicate (recommended = 90000 - 10% copay = 81000)
        admin_client = _make_client(db_session, tenant.id, admin_user.id)
        r_adj = admin_client.post(
            f"/api/v1/insurance/claims/{claim_id}/adjudicate",
            json={"decision": "approve"},
        )
        assert r_adj.status_code == 200, r_adj.text
        assert r_adj.json()["status"] == "approved"
        assert Decimal(r_adj.json()["approved_amount"]) == Decimal("81000.00")

        # Settle
        r_set = admin_client.post(
            f"/api/v1/insurance/claims/{claim_id}/settle",
            json={"settlement_reference": "UTR-CSH-998877"},
        )
        assert r_set.status_code == 200, r_set.text
        assert r_set.json()["status"] == "settled"
        assert Decimal(r_set.json()["settled_amount"]) == Decimal("81000.00")

        db_session.refresh(policy)
        assert policy.remaining_sum_insured == Decimal("419000.00")

        # Timeline
        r_tl = admin_client.get(f"/api/v1/insurance/claims/{claim_id}/timeline")
        assert r_tl.status_code == 200
        statuses = [e["to_status"] for e in r_tl.json()]
        assert statuses == ["submitted", "preauth_approved", "under_review", "approved", "settled"]

        # Ensure no medical details in AuditLog
        logs = db_session.query(AuditLog).filter(AuditLog.record_id == str(claim_id)).all()
        assert len(logs) >= 4
        for log in logs:
            joined = str(log.after_data or {})
            assert "Appendicitis" not in joined
    finally:
        app.dependency_overrides.clear()


def test_reimbursement_query_resubmit_partial_approve_and_isolation(db_session):
    tenant1, admin1, sales1 = _setup_tenant_and_users(db_session, "ReimbTenant1")
    tenant2, admin2, _ = _setup_tenant_and_users(db_session, "ReimbTenant2")
    policy1, pm1, _, _ = _seed_active_policy(db_session, tenant1.id, date(2026, 1, 1))

    try:
        c1_sales = _make_client(db_session, tenant1.id, sales1.id)
        r_sub = c1_sales.post(
            "/api/v1/insurance/claims/reimbursement",
            json={
                "policy_id": str(policy1.id),
                "policy_member_id": str(pm1.id),
                "diagnosis": "Dengue Fever Hospitalization",
                "admission_date": "2026-04-10",
                "discharge_date": "2026-04-14",
                "room_rent_per_day": 4000,
                "claimed_amount": 50000,
                "documents": [{"doc_type": "discharge_summary", "file_name": "ds.pdf", "url": "https://cdn.example.com/ds.pdf"}],
            },
        )
        assert r_sub.status_code == 201, r_sub.text
        claim_id = r_sub.json()["id"]

        # Query raised
        c1_admin = _make_client(db_session, tenant1.id, admin1.id)
        r_q = c1_admin.post(
            f"/api/v1/insurance/claims/{claim_id}/query",
            json={"query_message": "Please upload original pharmacy receipts."},
        )
        assert r_q.status_code == 200
        assert r_q.json()["status"] == "query_raised"

        # Resubmit (Tenant Admin has ins_claim.update)
        r_res = c1_admin.post(
            f"/api/v1/insurance/claims/{claim_id}/resubmit",
            json={
                "documents": [{"doc_type": "pharmacy_bill", "file_name": "rx.pdf", "url": "https://cdn.example.com/rx.pdf"}],
                "note": "Uploaded pharmacy bills",
            },
        )
        assert r_res.status_code == 200
        assert r_res.json()["status"] == "under_review"

        # Partial approve
        c1_admin = _make_client(db_session, tenant1.id, admin1.id)
        r_pa = c1_admin.post(
            f"/api/v1/insurance/claims/{claim_id}/adjudicate",
            json={"decision": "partial_approve", "approved_amount": 40000, "note": "Non-medical consumables deducted"},
        )
        assert r_pa.status_code == 200, r_pa.text
        assert r_pa.json()["status"] == "approved"
        assert r_pa.json()["breakdown_json"]["is_partial"] is True
        assert Decimal(r_pa.json()["approved_amount"]) == Decimal("40000.00")

        # Tenant isolation check
        c2_admin = _make_client(db_session, tenant2.id, admin2.id)
        assert c2_admin.get(f"/api/v1/insurance/claims/{claim_id}").status_code == 404
        assert c2_admin.get(f"/api/v1/insurance/claims/{claim_id}/timeline").status_code == 404
    finally:
        app.dependency_overrides.clear()
