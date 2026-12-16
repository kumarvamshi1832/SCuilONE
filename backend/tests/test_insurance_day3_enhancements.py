"""Tests for Day 3 Health Insurance Enhancements:
1. Top-Up deductible_amount (plan -> policy -> deterministic claim rule deduction)
2. Mandatory loading_reason (or underwriter_notes) when loading_percent > 0
3. Customer Accept / Decline Terms (Customer Portal & Staff) + block issuance if declined
4. Free-Look Refund Tracking (pending refund on cancel + POST /policies/{id}/refund)
"""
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
    InsCustomer,
    InsMember,
    InsPlan,
    InsPlanRequirement,
    InsPlanSuggestion,
    InsProposal,
)
from app.core.timeutils import utcnow_naive
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole
from app.routes import customer_portal as portal_routes
from app.routes import customer_portal_insurance as portal_ins_routes
from app.routes import insurance_catalog as catalog_routes
from app.routes import insurance_claims as claim_routes
from app.routes import insurance_policies as policy_routes
from app.routes import insurance_proposals as proposal_routes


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
        name="Enhancements Insurer",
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

    admin_role = _ensure_role_with_perms(db_session, "Tenant Admin")
    admin_user = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        email=f"admin-{uuid.uuid4().hex[:6]}@example.com",
        password="hashed_password_placeholder",
        full_name="Tenant Admin",
        status="Active",
    )
    db_session.add(admin_user)
    db_session.flush()
    db_session.add(UserRole(user_id=admin_user.id, role_id=admin_role.id))

    def _mk_customer(name: str):
        acct = Account(id=uuid.uuid4(), tenant_id=tenant.id, name=f"{name} Household")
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
            password_hash="hashed_pw",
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

    member_a = InsMember(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        customer_id=cust_a.id,
        full_name="Ravi Sharma",
        relation="self",
        dob=date(1990, 4, 15),
        gender="male",
        is_smoker=False,
    )
    db_session.add(member_a)
    db_session.commit()
    return tenant, admin_user, portal_a, portal_b, cust_a, member_a


def _make_staff_client(db_session, tenant_id, user_id):
    def override_db():
        yield db_session

    def override_user():
        return {"tenant_id": str(tenant_id), "user_id": str(user_id), "is_platform_admin": False}

    for mod in (core_deps, core_modules, catalog_routes, proposal_routes, policy_routes, claim_routes):
        if hasattr(mod, "get_db"):
            app.dependency_overrides[mod.get_db] = override_db
    app.dependency_overrides[core_deps.require_active_user] = override_user
    return TestClient(app)


def _make_portal_client(db_session, portal_user: CustomerPortalUser):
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


def test_topup_deductible_mandatory_loading_terms_and_refund_flow(db_session):
    tenant, admin_user, portal_a, portal_b, cust_a, member_a = _setup_world(db_session)

    try:
        staff = _make_staff_client(db_session, tenant.id, admin_user.id)

        # 1. Create Super Top-Up plan with 300,000 deductible & 10% copay
        r_plan = staff.post(
            "/api/v1/insurance/plans",
            json={
                "name": "Super Top-Up Shield",
                "plan_code": f"TOPUP-{uuid.uuid4().hex[:6].upper()}",
                "plan_type": "top_up",
                "status": "active",
                "sum_insured_options": [1000000],
                "tenure_options": [1],
                "deductible_amount": 300000.00,
                "copay_percent": 10.00,
                "room_rent_cap_percent": 2.00,
                "initial_waiting_days": 30,
                "ped_waiting_months": 24,
                "specific_disease_waiting_months": 12,
            },
        )
        assert r_plan.status_code == 201, r_plan.text
        plan_id = r_plan.json()["id"]
        assert Decimal(str(r_plan.json()["deductible_amount"])) == Decimal("300000.00")

        # Seed requirement + interested suggestion & create proposal
        req = InsPlanRequirement(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            customer_id=cust_a.id,
            plan_type="top_up",
            sum_insured_wanted=Decimal("1000000.00"),
            tenure_years=1,
            city_tier=1,
            member_ids=[str(member_a.id)],
            status="quoted",
        )
        db_session.add(req)
        db_session.flush()

        sugg = InsPlanSuggestion(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            requirement_id=req.id,
            plan_id=uuid.UUID(plan_id),
            suggested_by_user_id=admin_user.id,
            estimated_base_premium=Decimal("8474.58"),
            riders_total=Decimal("0.00"),
            floater_discount=Decimal("0.00"),
            gst_amount=Decimal("1525.42"),
            total_payable=Decimal("10000.00"),
            breakdown_json={"sum_insured": 1000000, "tenure_years": 1, "total_payable": "10000.00"},
            customer_decision="interested",
            valid_until=utcnow_naive() + timedelta(days=30),
        )
        db_session.add(sugg)
        db_session.commit()

        r_prop = staff.post(
            "/api/v1/insurance/proposals",
            json={
                "suggestion_id": str(sugg.id),
                "form_data": {"occupation": "Engineer"},
                "medical_declaration": {"diabetes_type_2": True},
            },
        )
        assert r_prop.status_code == 201, r_prop.text
        prop_id = r_prop.json()["id"]

        assert staff.post(f"/api/v1/insurance/proposals/{prop_id}/submit").status_code == 200

        # 2. Mandatory loading_reason when loading_percent > 0
        r_bad_uw = staff.post(
            f"/api/v1/insurance/underwriting/{prop_id}/decide",
            json={"decision": "approved", "loading_percent": 15.00},
        )
        assert r_bad_uw.status_code == 400

        r_ok_uw = staff.post(
            f"/api/v1/insurance/underwriting/{prop_id}/decide",
            json={
                "decision": "approved",
                "loading_percent": 15.00,
                "loading_reason": "15% loading due to Type-2 Diabetes",
                "exclusions": ["Pre-existing knee surgery"],
            },
        )
        assert r_ok_uw.status_code == 200, r_ok_uw.text
        uw_data = r_ok_uw.json()
        assert uw_data["loading_reason"] == "15% loading due to Type-2 Diabetes"
        assert Decimal(str(uw_data["final_payable"])) == Decimal("11500.00")
        assert uw_data["customer_acceptance_status"] == "pending"

        # 3. Customer Portal Accept / Decline Terms + cross-customer isolation
        portal_b_client = _make_portal_client(db_session, portal_b)
        assert (
            portal_b_client.post(
                f"/api/v1/customer-portal/insurance/proposals/{prop_id}/respond-terms",
                json={"decision": "declined"},
            ).status_code
            == 404
        )

        portal_a_client = _make_portal_client(db_session, portal_a)
        r_dec = portal_a_client.post(
            f"/api/v1/customer-portal/insurance/proposals/{prop_id}/respond-terms",
            json={"decision": "declined", "note": "Loading is too high"},
        )
        assert r_dec.status_code == 200
        assert r_dec.json()["customer_acceptance_status"] == "declined"

        # Issuance blocked when customer declined terms
        staff = _make_staff_client(db_session, tenant.id, admin_user.id)
        r_blocked = staff.post(
            "/api/v1/insurance/policies/issue",
            json={
                "proposal_id": prop_id,
                "start_date": "2026-01-01",
                "nominee_name": "Priya Sharma",
                "nominee_relation": "spouse",
            },
        )
        assert r_blocked.status_code == 400

        # Customer accepts terms via Staff endpoint (or Portal) -> issuance succeeds
        r_acc = staff.post(
            f"/api/v1/insurance/proposals/{prop_id}/customer-terms",
            json={"decision": "accepted", "note": "Customer agreed after callback"},
        )
        assert r_acc.status_code == 200
        assert r_acc.json()["customer_acceptance_status"] == "accepted"
        assert r_acc.json()["customer_accepted_at"] is not None

        r_pol = staff.post(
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
        policy_id = pol_data["id"]
        pm_id = pol_data["members"][0]["id"]
        assert Decimal(str(pol_data["deductible_amount"])) == Decimal("300000.00")
        assert pol_data["refund_status"] == "not_applicable"

        # Record & verify payment so policy becomes active
        r_pay = staff.post(
            f"/api/v1/insurance/policies/{policy_id}/payments",
            json={"amount": 11500.00, "payment_mode": "upi", "reference_number": "UPI-TOPUP-01"},
        )
        assert r_pay.status_code == 201, r_pay.text
        pay_id = r_pay.json()["id"]
        assert (
            staff.post(
                f"/api/v1/insurance/policies/{policy_id}/payments/{pay_id}/verify",
                json={"decision": "verified", "verification_notes": "Matched"},
            ).status_code
            == 200
        )

        # 4a. Top-Up deductible rule engine: bill below 300,000 -> 0.00 payable
        r_prev_low = staff.post(
            "/api/v1/insurance/claims/rule-preview",
            json={
                "policy_id": policy_id,
                "policy_member_id": pm_id,
                "claim_type": "reimbursement",
                "diagnosis": "Acute Appendicitis",
                "admission_date": "2026-06-01",
                "discharge_date": "2026-06-03",
                "room_rent_per_day": 5000,
                "claimed_amount": 200000,
            },
        )
        assert r_prev_low.status_code == 200, r_prev_low.text
        low_json = r_prev_low.json()
        assert Decimal(str(low_json["recommended_payable"])) == Decimal("0.00")
        assert Decimal(str(low_json["breakdown"]["deductible_deduction"])) == Decimal("200000.00")

        # 4b. Top-Up deductible rule engine: bill 450,000 -> (450,000 - 300,000) = 150,000 -> 10% copay -> 135,000
        r_prev_high = staff.post(
            "/api/v1/insurance/claims/rule-preview",
            json={
                "policy_id": policy_id,
                "policy_member_id": pm_id,
                "claim_type": "reimbursement",
                "diagnosis": "Cardiac Angioplasty",
                "admission_date": "2026-06-01",
                "discharge_date": "2026-06-03",
                "room_rent_per_day": 5000,
                "claimed_amount": 450000,
            },
        )
        assert r_prev_high.status_code == 200, r_prev_high.text
        high_json = r_prev_high.json()
        assert Decimal(str(high_json["breakdown"]["deductible_deduction"])) == Decimal("300000.00")
        assert Decimal(str(high_json["breakdown"]["after_deductible"])) == Decimal("150000.00")
        assert Decimal(str(high_json["breakdown"]["copay_deduction"])) == Decimal("15000.00")
        assert Decimal(str(high_json["recommended_payable"])) == Decimal("135000.00")

        # 5. Free-Look Cancel & Refund Tracking
        # Cannot refund before free-look cancel
        assert (
            staff.post(
                f"/api/v1/insurance/policies/{policy_id}/refund",
                json={"refund_mode": "neft", "refund_reference": "UTR-EARLY"},
            ).status_code
            == 400
        )

        r_cancel = staff.post(
            f"/api/v1/insurance/policies/{policy_id}/free-look-cancel",
            json={"reason": "Customer requested cancellation", "cancel_date": "2026-01-10"},
        )
        assert r_cancel.status_code == 200, r_cancel.text
        c_data = r_cancel.json()
        assert c_data["status"] == "cancelled"
        assert c_data["refund_status"] == "pending"
        assert Decimal(str(c_data["refund_amount"])) == Decimal("11500.00")

        # Cannot refund more than verified amount
        assert (
            staff.post(
                f"/api/v1/insurance/policies/{policy_id}/refund",
                json={"refund_amount": 15000.00, "refund_mode": "neft", "refund_reference": "UTR-EXCESS"},
            ).status_code
            == 400
        )

        # Process valid refund
        r_ref = staff.post(
            f"/api/v1/insurance/policies/{policy_id}/refund",
            json={"refund_mode": "neft", "refund_reference": "UTR-REFUND-2026-001"},
        )
        assert r_ref.status_code == 200, r_ref.text
        ref_data = r_ref.json()
        assert ref_data["refund_status"] == "processed"
        assert Decimal(str(ref_data["refund_amount"])) == Decimal("11500.00")
        assert ref_data["refund_mode"] == "neft"
        assert ref_data["refund_reference"] == "UTR-REFUND-2026-001"
        assert ref_data["refunded_at"] is not None

        # Duplicate refund blocked
        assert (
            staff.post(
                f"/api/v1/insurance/policies/{policy_id}/refund",
                json={"refund_mode": "neft", "refund_reference": "UTR-DUP"},
            ).status_code
            == 400
        )
    finally:
        app.dependency_overrides.clear()
