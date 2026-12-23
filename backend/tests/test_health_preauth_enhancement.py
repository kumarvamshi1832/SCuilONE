"""Tests for Health Cashless Pre-Auth Enhancement requests."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.industry_pack import IndustryPack
from app.models.insurance import (
    InsClaim,
    InsCustomer,
    InsPlan,
    InsPolicy,
    InsPolicyMember,
    InsProposal,
)
from app.models.role import Role
from app.models.tenant import Tenant
from app.models.tenant_industry_config import TenantIndustryConfig
from app.models.user import User
from app.models.user_role import UserRole


def _setup_world(db_session):
    seed_roles_data(db_session)
    seed_permissions_data(db_session)
    seed_role_permissions_data(db_session)

    pack = db_session.query(IndustryPack).filter(IndustryPack.pack_key == "insurance_agencies").first()
    if not pack:
        pack = IndustryPack(
            id=uuid.uuid4(),
            pack_key="insurance_agencies",
            name="Insurance Agencies",
            description="Insurance Pack",
            version="1.0.0",
            is_active=True,
            default_config={"enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]},
        )
        db_session.add(pack)
        db_session.flush()

    owner_role = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    slug = uuid.uuid4().hex[:6]

    t1 = Tenant(id=uuid.uuid4(), name=f"EnhT1 {slug}", industry="insurance_agencies", business_type=None, status="Active")
    t2 = Tenant(id=uuid.uuid4(), name=f"EnhT2 {slug}", industry="insurance_agencies", business_type=None, status="Active")
    db_session.add_all([t1, t2])
    db_session.flush()
    for t in (t1, t2):
        db_session.add(
            TenantIndustryConfig(
                id=uuid.uuid4(),
                tenant_id=t.id,
                industry_pack_id=pack.id,
                overrides={"enabled_modules": ["leads", "contacts", "accounts", "deals", "catalog", "customers", "agency_channel"]},
            )
        )

    u1 = User(id=uuid.uuid4(), tenant_id=t1.id, full_name="Admin1", email=f"adm1_{slug}@enh.local", password="h", status="Active")
    u2 = User(id=uuid.uuid4(), tenant_id=t2.id, full_name="Admin2", email=f"adm2_{slug}@enh.local", password="h", status="Active")
    db_session.add_all([u1, u2])
    db_session.flush()
    db_session.add_all([
        UserRole(user_id=u1.id, role_id=owner_role.id),
        UserRole(user_id=u2.id, role_id=owner_role.id),
    ])

    cust = InsCustomer(
        id=uuid.uuid4(), tenant_id=t1.id, full_name="Ravi Kumar",
        phone=f"94411{uuid.uuid4().hex[:5]}", email=f"ravi_{slug}@enh.local",
    )
    db_session.add(cust)
    db_session.flush()
    plan = InsPlan(
        id=uuid.uuid4(), tenant_id=t1.id, name="Health Flex", plan_code=f"HF-{slug}",
        plan_type="individual", sum_insured_options=[100000], status="active", is_active=True,
    )
    db_session.add(plan)
    db_session.flush()
    prop = InsProposal(
        id=uuid.uuid4(), tenant_id=t1.id, proposal_number=f"HP-{slug}", customer_id=cust.id, plan_id=plan.id,
        base_payable=Decimal("5000.00"), final_payable=Decimal("5000.00"),
        underwriting_status="approved", customer_acceptance_status="accepted",
    )
    db_session.add(prop)
    db_session.flush()
    pol = InsPolicy(
        id=uuid.uuid4(), tenant_id=t1.id, policy_number=f"HPOL-{slug}", proposal_id=prop.id, customer_id=cust.id,
        plan_id=plan.id, sum_insured=Decimal("100000.00"), remaining_sum_insured=Decimal("100000.00"),
        total_premium=Decimal("5000.00"), status="active", payment_status="verified",
        start_date=date.today() - timedelta(days=30), end_date=date.today() + timedelta(days=335),
    )
    db_session.add(pol)
    db_session.flush()
    mem = InsPolicyMember(
        id=uuid.uuid4(), tenant_id=t1.id, policy_id=pol.id, full_name="Ravi Kumar",
        relation="self", dob=date(1988, 4, 15),
    )
    db_session.add(mem)
    db_session.flush()
    claim = InsClaim(
        id=uuid.uuid4(), tenant_id=t1.id, claim_number=f"HCLM-{slug}", policy_id=pol.id,
        policy_member_id=mem.id, claim_type="cashless", diagnosis="Surgery",
        admission_date=date.today(), preauth_amount=Decimal("60000.00"),
        claimed_amount=Decimal("60000.00"), approved_amount=Decimal("60000.00"),
        status="preauth_approved", breakdown_json={"eligible": True, "stage": "preauth_approved"},
    )
    db_session.add(claim)
    db_session.commit()

    return {
        "staff1_ctx": {"user_id": str(u1.id), "tenant_id": str(t1.id), "role": "Tenant Owner", "email": u1.email},
        "staff2_ctx": {"user_id": str(u2.id), "tenant_id": str(t2.id), "role": "Tenant Owner", "email": u2.email},
        "claim": claim,
    }


def test_health_preauth_enhancement_flow_cap_and_isolation(db_session, api_client_factory):
    w = _setup_world(db_session)
    staff1 = api_client_factory(staff_ctx=w["staff1_ctx"])
    staff2 = api_client_factory(staff_ctx=w["staff2_ctx"])
    claim = w["claim"]

    # 1. Submit enhancement request (+30000 over 60000 approved)
    r = staff1.post(
        f"/api/v1/insurance/claims/{claim.id}/enhancements",
        json={"additional_requested_amount": "30000.00", "medical_justification": "Extended ICU stay required."},
    )
    assert r.status_code == 201, r.text
    enh1 = r.json()
    assert enh1["status"] == "submitted"
    assert Decimal(enh1["previous_approved_amount"]) == Decimal("60000.00")
    assert Decimal(enh1["additional_requested_amount"]) == Decimal("30000.00")

    # Cross-tenant 404 isolation
    assert staff2.get(f"/api/v1/insurance/claims/{claim.id}/enhancements").status_code == 404
    assert staff2.post(
        f"/api/v1/insurance/claims/{claim.id}/enhancements/{enh1['id']}/decision",
        json={"decision": "approved"},
    ).status_code == 404

    # 2. Reject without decision_reason -> 422
    assert staff1.post(
        f"/api/v1/insurance/claims/{claim.id}/enhancements/{enh1['id']}/decision",
        json={"decision": "rejected"},
    ).status_code == 422

    # 3. Partially approve +25000 -> parent pre-auth approved_amount becomes 85000
    r = staff1.post(
        f"/api/v1/insurance/claims/{claim.id}/enhancements/{enh1['id']}/decision",
        json={
            "decision": "partially_approved",
            "approved_additional_amount": "25000.00",
            "decision_reason": "Approved per ICU tariff cap.",
        },
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "partially_approved"
    assert Decimal(r.json()["approved_additional_amount"]) == Decimal("25000.00")

    db_session.refresh(claim)
    assert Decimal(str(claim.approved_amount)) == Decimal("85000.00")

    # 4. Sum-insured cap enforced: 85000 + 20000 = 105000 > remaining_sum_insured (100000) -> 400
    r2 = staff1.post(
        f"/api/v1/insurance/claims/{claim.id}/enhancements",
        json={"additional_requested_amount": "20000.00", "medical_justification": "Additional lab tests."},
    )
    assert r2.status_code == 201, r2.text
    enh2 = r2.json()
    assert Decimal(enh2["previous_approved_amount"]) == Decimal("85000.00")

    r_over = staff1.post(
        f"/api/v1/insurance/claims/{claim.id}/enhancements/{enh2['id']}/decision",
        json={"decision": "approved"},
    )
    assert r_over.status_code == 400, r_over.text
    assert "remaining sum insured" in r_over.json()["detail"].lower()

    # List returns both enhancements
    lst = staff1.get(f"/api/v1/insurance/claims/{claim.id}/enhancements")
    assert lst.status_code == 200
    assert len(lst.json()) == 2
