"""Tests for Day 3 Phase 5: Customer Portal Proposals, Policies, Free-Look Cancel, Claims & Timeline."""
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
from app.routes import customer_portal as portal_routes
from app.routes import customer_portal_insurance as portal_ins_routes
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


def _setup_portal_day3_world(db_session):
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
        name="Portal Day3 Insurer",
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

    plan = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="Gold Family Floater",
        plan_code=f"PLN-{uuid.uuid4().hex[:6].upper()}",
        plan_type="family_floater",
        status="active",
        sum_insured_options=[500000, 1000000],
        tenure_options=[1],
        room_rent_cap_percent=Decimal("1.00"),
        copay_percent=Decimal("0.00"),
        initial_waiting_days=30,
        ped_waiting_months=36,
        specific_disease_waiting_months=24,
    )
    db_session.add(plan)
    db_session.flush()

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
    portal_b, cust_b = _mk_customer("Anita Verma")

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
    db_session.flush()

    prop_a = InsProposal(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        proposal_number=f"INSPROP-{uuid.uuid4().hex[:8].upper()}",
        customer_id=cust_a.id,
        plan_id=plan.id,
        base_payable=Decimal("22000.00"),
        loading_percent=Decimal("0.00"),
        loading_amount=Decimal("0.00"),
        final_payable=Decimal("22000.00"),
        underwriting_status="approved",
    )
    db_session.add(prop_a)
    db_session.flush()

    start_dt = date(2026, 1, 1)
    policy_a = InsPolicy(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_number=f"INSPOL-{uuid.uuid4().hex[:8].upper()}",
        proposal_id=prop_a.id,
        customer_id=cust_a.id,
        plan_id=plan.id,
        sum_insured=Decimal("500000.00"),
        remaining_sum_insured=Decimal("500000.00"),
        total_premium=Decimal("22000.00"),
        loading_percent=Decimal("0.00"),
        exclusions=[],
        copay_percent=Decimal("0.00"),
        room_rent_cap_percent=Decimal("1.00"),
        proportionate_deduction=True,
        initial_waiting_days=30,
        ped_waiting_months=36,
        specific_disease_waiting_months=24,
        start_date=start_dt,
        end_date=start_dt + timedelta(days=364),
        free_look_end_date=start_dt + timedelta(days=14),
        policy_documents=[{"doc_type": "policy_schedule", "file_name": "schedule.pdf", "url": "https://cdn.example.com/schedule.pdf"}],
        status="active",
        payment_status="verified",
    )
    db_session.add(policy_a)
    db_session.flush()

    pm_a = InsPolicyMember(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=policy_a.id,
        member_id=member_a.id,
        full_name="Ravi Sharma",
        relation="self",
        dob=member_a.dob,
        gender="male",
        is_smoker=False,
        conditions_snapshot=[],
    )
    db_session.add(pm_a)
    db_session.commit()

    return tenant, admin_user, portal_a, cust_a, portal_b, prop_a, policy_a, pm_a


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

    app.dependency_overrides[portal_ins_routes.get_db] = override_db
    app.dependency_overrides[portal_routes.require_portal_user] = override_portal
    app.dependency_overrides[core_modules.get_db] = override_db
    return TestClient(app)


def _make_staff_client(db_session, tenant_id, user_id):
    def override_db():
        yield db_session

    def override_user():
        return {"tenant_id": str(tenant_id), "user_id": str(user_id), "is_platform_admin": False}

    app.dependency_overrides[claim_routes.get_db] = override_db
    app.dependency_overrides[core_deps.get_db] = override_db
    app.dependency_overrides[core_modules.get_db] = override_db
    app.dependency_overrides[core_deps.require_active_user] = override_user
    return TestClient(app)


def test_portal_day3_proposals_policies_claims_resubmit_and_isolation(db_session):
    tenant, admin_user, portal_a, _, portal_b, prop_a, policy_a, pm_a = _setup_portal_day3_world(db_session)

    try:
        client_a = _make_portal_client(db_session, portal_a)

        # 1. Proposals
        r_props = client_a.get("/api/v1/customer-portal/insurance/proposals")
        assert r_props.status_code == 200
        assert r_props.json()["total"] == 1
        assert client_a.get(f"/api/v1/customer-portal/insurance/proposals/{prop_a.id}").status_code == 200

        # 2. Policies + documents
        r_pols = client_a.get("/api/v1/customer-portal/insurance/policies")
        assert r_pols.status_code == 200
        assert r_pols.json()["total"] == 1
        r_pol = client_a.get(f"/api/v1/customer-portal/insurance/policies/{policy_a.id}")
        assert r_pol.status_code == 200
        assert len(r_pol.json()["policy_documents"]) == 1
        assert len(r_pol.json()["members"]) == 1

        # 3. Submit reimbursement claim from portal
        r_clm = client_a.post(
            "/api/v1/customer-portal/insurance/claims/reimbursement",
            json={
                "policy_id": str(policy_a.id),
                "policy_member_id": str(pm_a.id),
                "diagnosis": "Viral Pneumonia",
                "admission_date": "2026-03-10",
                "discharge_date": "2026-03-13",
                "room_rent_per_day": 4000,
                "claimed_amount": 35000,
                "documents": [{"doc_type": "discharge_summary", "file_name": "ds.pdf", "url": "https://cdn.example.com/ds.pdf"}],
            },
        )
        assert r_clm.status_code == 201, r_clm.text
        claim_id = r_clm.json()["id"]

        # 4. Staff raises query
        staff_client = _make_staff_client(db_session, tenant.id, admin_user.id)
        r_q = staff_client.post(
            f"/api/v1/insurance/claims/{claim_id}/query",
            json={"query_message": "Please upload final hospital receipt."},
        )
        assert r_q.status_code == 200

        # 5. Customer A resubmits & checks timeline
        client_a = _make_portal_client(db_session, portal_a)
        r_res = client_a.post(
            f"/api/v1/customer-portal/insurance/claims/{claim_id}/resubmit",
            json={
                "documents": [{"doc_type": "receipt", "file_name": "rcpt.pdf", "url": "https://cdn.example.com/rcpt.pdf"}],
                "note": "Uploaded hospital receipt",
            },
        )
        assert r_res.status_code == 200
        assert r_res.json()["status"] == "under_review"

        r_tl = client_a.get(f"/api/v1/customer-portal/insurance/claims/{claim_id}/timeline")
        assert r_tl.status_code == 200
        assert [e["to_status"] for e in r_tl.json()] == ["submitted", "query_raised", "under_review"]

        # 6. Customer B cannot access Customer A's resources
        client_b = _make_portal_client(db_session, portal_b)
        assert client_b.get(f"/api/v1/customer-portal/insurance/proposals/{prop_a.id}").status_code == 404
        assert client_b.get(f"/api/v1/customer-portal/insurance/policies/{policy_a.id}").status_code == 404
        assert client_b.get(f"/api/v1/customer-portal/insurance/claims/{claim_id}").status_code == 404
        assert client_b.get(f"/api/v1/customer-portal/insurance/claims/{claim_id}/timeline").status_code == 404
        assert client_b.post(
            f"/api/v1/customer-portal/insurance/policies/{policy_a.id}/free-look-cancel",
            json={"reason": "Unauthorized attempt", "cancel_date": "2026-01-05"},
        ).status_code == 404

        # 7. Free-look cancel: expired date -> 400; valid date -> cancelled
        client_a = _make_portal_client(db_session, portal_a)
        r_late = client_a.post(
            f"/api/v1/customer-portal/insurance/policies/{policy_a.id}/free-look-cancel",
            json={"reason": "Changed mind", "cancel_date": "2026-02-01"},
        )
        assert r_late.status_code == 400

        r_ok = client_a.post(
            f"/api/v1/customer-portal/insurance/policies/{policy_a.id}/free-look-cancel",
            json={"reason": "Changed mind within 15 days", "cancel_date": "2026-01-10"},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["status"] == "cancelled"
        assert r_ok.json()["is_free_look_cancel"] is True
    finally:
        app.dependency_overrides.clear()
