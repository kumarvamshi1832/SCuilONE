"""Tests for Day 3 Phase 3: Policy issuance, payment verification, documents & 15-day free-look cancel."""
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
    InsCustomer,
    InsMember,
    InsMemberCondition,
    InsPlan,
    InsPlanRequirement,
    InsPlanSuggestion,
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

    app.dependency_overrides[policy_routes.get_db] = override_db
    app.dependency_overrides[core_deps.get_db] = override_db
    app.dependency_overrides[core_modules.get_db] = override_db
    app.dependency_overrides[core_deps.require_active_user] = override_user
    return TestClient(app)


def _seed_proposal(db_session, tenant_id, uw_status="approved"):
    customer = InsCustomer(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        full_name="Ravi Sharma",
        phone=f"+9198{uuid.uuid4().hex[:8]}",
        city="Hyderabad",
        city_tier=1,
        kyc_status="verified",
    )
    db_session.add(customer)
    db_session.flush()

    member = InsMember(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        customer_id=customer.id,
        full_name="Ravi Sharma",
        relation="self",
        dob=date(1988, 5, 14),
        is_smoker=False,
    )
    db_session.add(member)
    db_session.flush()

    db_session.add(
        InsMemberCondition(
            id=uuid.uuid4(),
            tenant_id=tenant_id,
            member_id=member.id,
            condition_name="Thyroid",
            since_year=2021,
            on_medication=True,
        )
    )

    plan = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        name="SecureCare Family",
        plan_code=f"SC-{uuid.uuid4().hex[:6]}",
        plan_type="family_floater",
        status="active",
        min_entry_age=18,
        max_entry_age=65,
        sum_insured_options=[500000],
        tenure_options=[1],
        copay_percent=Decimal("10.00"),
        copay_from_age=60,
        room_rent_cap_percent=Decimal("1.00"),
        sub_limits={"cataract": 40000},
        exclusions=["cosmetic_surgery"],
        gst_percent=Decimal("18.00"),
        is_active=True,
    )
    db_session.add(plan)
    db_session.flush()

    req = InsPlanRequirement(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        customer_id=customer.id,
        plan_type="family_floater",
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
        tenant_id=tenant_id,
        requirement_id=req.id,
        plan_id=plan.id,
        estimated_base_premium=Decimal("10000.00"),
        riders_total=Decimal("0.00"),
        floater_discount=Decimal("0.00"),
        gst_amount=Decimal("1800.00"),
        total_payable=Decimal("11800.00"),
        breakdown_json={"sum_insured": "500000.00", "tenure_years": 1},
        customer_decision="interested",
    )
    db_session.add(sugg)
    db_session.flush()

    prop = InsProposal(
        id=uuid.uuid4(),
        tenant_id=tenant_id,
        proposal_number=f"INSP-{uuid.uuid4().hex[:6].upper()}",
        customer_id=customer.id,
        requirement_id=req.id,
        suggestion_id=sugg.id,
        plan_id=plan.id,
        base_payable=Decimal("11800.00"),
        loading_percent=Decimal("10.00"),
        loading_amount=Decimal("1180.00"),
        final_payable=Decimal("12980.00"),
        exclusions=["pre_existing_knee"],
        underwriting_status=uw_status,
    )
    db_session.add(prop)
    db_session.commit()
    return prop


def test_policy_issue_payment_verification_docs_and_freelook_cancel(db_session):
    tenant, admin_user, sales_user = _setup_tenant_and_users(db_session, "Policy Insurer A")
    draft_prop = _seed_proposal(db_session, tenant.id, uw_status="draft")
    approved_prop = _seed_proposal(db_session, tenant.id, uw_status="approved")

    try:
        sales_client = _make_client(db_session, tenant.id, sales_user.id)

        # Cannot issue from non-approved proposal
        bad_issue = sales_client.post(
            "/api/v1/insurance/policies/issue",
            json={
                "proposal_id": str(draft_prop.id),
                "nominee_name": "Meera Sharma",
                "nominee_relation": "spouse",
            },
        )
        assert bad_issue.status_code == 400

        # Issue from approved proposal
        start = date(2026, 12, 16)
        issue_resp = sales_client.post(
            "/api/v1/insurance/policies/issue",
            json={
                "proposal_id": str(approved_prop.id),
                "start_date": start.isoformat(),
                "nominee_name": "Meera Sharma",
                "nominee_relation": "spouse",
                "nominee_phone": "+919876543211",
            },
        )
        assert issue_resp.status_code == 201, issue_resp.text
        pol = issue_resp.json()
        assert pol["policy_number"].startswith("INSPOL-")
        assert pol["status"] == "pending_payment"
        assert pol["payment_status"] == "pending"
        assert pol["free_look_end_date"] == (start + timedelta(days=15)).isoformat()
        assert len(pol["members"]) == 1
        assert len(pol["members"][0]["conditions_snapshot"]) == 1
        assert "pre_existing_knee" in pol["exclusions"]
        policy_id = pol["id"]

        # Duplicate issue -> 409
        dup_issue = sales_client.post(
            "/api/v1/insurance/policies/issue",
            json={
                "proposal_id": str(approved_prop.id),
                "nominee_name": "Meera Sharma",
                "nominee_relation": "spouse",
            },
        )
        assert dup_issue.status_code == 409

        # Admin uploads document + sales records payment (sales cannot verify -> 403)
        admin_client = _make_client(db_session, tenant.id, admin_user.id)
        doc_resp = admin_client.post(
            f"/api/v1/insurance/policies/{policy_id}/documents",
            json={
                "doc_type": "policy_schedule",
                "file_name": "schedule.pdf",
                "url": "https://cdn.example.com/schedule.pdf",
            },
        )
        assert doc_resp.status_code == 200
        assert len(doc_resp.json()["policy_documents"]) == 1

        pay1 = admin_client.post(
            f"/api/v1/insurance/policies/{policy_id}/payments",
            json={
                "amount": "12980.00",
                "payment_mode": "upi",
                "reference_number": "UTR-BAD-001",
            },
        )
        assert pay1.status_code == 201, pay1.text
        pay1_id = pay1.json()["id"]

        # sales_agent lacks ins_policy.verify_payment -> 403
        sales_client = _make_client(db_session, tenant.id, sales_user.id)
        assert (
            sales_client.post(
                f"/api/v1/insurance/policies/{policy_id}/payments/{pay1_id}/verify",
                json={"decision": "verified"},
            ).status_code
            == 403
        )

        # Finance rejects pay1 -> policy remains pending_payment
        admin_client = _make_client(db_session, tenant.id, admin_user.id)
        rej = admin_client.post(
            f"/api/v1/insurance/policies/{policy_id}/payments/{pay1_id}/verify",
            json={"decision": "rejected", "verification_notes": "UTR mismatch"},
        )
        assert rej.status_code == 200
        assert rej.json()["verification_status"] == "rejected"
        assert admin_client.get(f"/api/v1/insurance/policies/{policy_id}").json()["status"] == "pending_payment"

        # Re-enter payment & verify -> policy becomes active
        pay2 = admin_client.post(
            f"/api/v1/insurance/policies/{policy_id}/payments",
            json={
                "amount": "12980.00",
                "payment_mode": "neft",
                "reference_number": "NEFT-OK-002",
            },
        )
        assert pay2.status_code == 201
        ver2 = admin_client.post(
            f"/api/v1/insurance/policies/{policy_id}/payments/{pay2.json()['id']}/verify",
            json={"decision": "verified", "verification_notes": "Cleared"},
        )
        assert ver2.status_code == 200
        assert ver2.json()["verification_status"] == "verified"

        pol_active = admin_client.get(f"/api/v1/insurance/policies/{policy_id}").json()
        assert pol_active["status"] == "active"
        assert pol_active["payment_status"] == "verified"

        # Free-look cancel after 15 days -> 400
        late_cancel = admin_client.post(
            f"/api/v1/insurance/policies/{policy_id}/free-look-cancel",
            json={"reason": "Changed mind", "cancel_date": (start + timedelta(days=16)).isoformat()},
        )
        assert late_cancel.status_code == 400

        # Free-look cancel within 15 days -> 200 cancelled
        ok_cancel = admin_client.post(
            f"/api/v1/insurance/policies/{policy_id}/free-look-cancel",
            json={"reason": "Requested within free-look", "cancel_date": (start + timedelta(days=10)).isoformat()},
        )
        assert ok_cancel.status_code == 200
        assert ok_cancel.json()["status"] == "cancelled"
        assert ok_cancel.json()["is_free_look_cancel"] is True
    finally:
        app.dependency_overrides.clear()


def test_policy_tenant_isolation(db_session):
    tenant_a, admin_a, _ = _setup_tenant_and_users(db_session, "Policy Alpha")
    tenant_b, admin_b, _ = _setup_tenant_and_users(db_session, "Policy Beta")
    prop_a = _seed_proposal(db_session, tenant_a.id, uw_status="approved")

    try:
        client_a = _make_client(db_session, tenant_a.id, admin_a.id)
        pol = client_a.post(
            "/api/v1/insurance/policies/issue",
            json={"proposal_id": str(prop_a.id), "nominee_name": "Nominee", "nominee_relation": "spouse"},
        ).json()

        client_b = _make_client(db_session, tenant_b.id, admin_b.id)
        assert client_b.get(f"/api/v1/insurance/policies/{pol['id']}").status_code == 404
        assert client_b.get("/api/v1/insurance/policies").json()["items"] == []
    finally:
        app.dependency_overrides.clear()
