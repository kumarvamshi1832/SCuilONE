"""Tests for Day 3 Phase 1: quote expiry, Day 3 models/constraints, and RBAC permissions."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.core.timeutils import utcnow_naive
from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.insurance import (
    InsClaim,
    InsClaimStatusHistory,
    InsCustomer,
    InsMember,
    InsPlan,
    InsPlanRequirement,
    InsPlanSuggestion,
    InsPolicy,
    InsPolicyMember,
    InsPolicyPayment,
    InsPremiumRate,
    InsProposal,
)
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.insurance_day2 import InsPlanSuggestRequest
from app.services.insurance_portal_service import respond_to_suggestion
from app.services.insurance_requirement_service import suggest_plan


def test_quote_expiry_default_and_portal_block(db_session):
    tenant = Tenant(id=uuid.uuid4(), name="Expiry Insurer", industry="insurance_agencies", business_type=None, status="Active")
    db_session.add(tenant)
    db_session.flush()
    user = User(id=uuid.uuid4(), tenant_id=tenant.id, full_name="Staff", email="staff@exp.local", password="h", status="Active")
    db_session.add(user)
    cust = InsCustomer(id=uuid.uuid4(), tenant_id=tenant.id, full_name="Cust", phone="9800000011")
    db_session.add(cust)
    db_session.flush()

    from app.models.account import Account
    from app.models.contact import Contact

    acct = Account(id=uuid.uuid4(), tenant_id=tenant.id, name="Cust Acct", created_by=user.id)
    db_session.add(acct)
    db_session.flush()
    contact = Contact(id=uuid.uuid4(), tenant_id=tenant.id, account_id=acct.id, full_name="Cust", created_by=user.id)
    db_session.add(contact)
    db_session.flush()
    cust.contact_id = contact.id

    mem = InsMember(id=uuid.uuid4(), tenant_id=tenant.id, customer_id=cust.id, full_name="Cust", relation="self", dob=date(1990, 1, 1))
    plan = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="Care Plan",
        plan_code="CARE-EXP",
        plan_type="individual",
        status="active",
        sum_insured_options=[500000],
        tenure_options=[1],
        is_active=True,
    )
    db_session.add_all([mem, plan])
    db_session.flush()
    db_session.add(
        InsPremiumRate(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            plan_id=plan.id,
            age_min=18,
            age_max=45,
            city_tier=1,
            sum_insured=500000,
            tenure_years=1,
            base_premium=10000,
            is_active=True,
        )
    )
    req = InsPlanRequirement(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        contact_id=contact.id,
        customer_id=cust.id,
        plan_type="individual",
        sum_insured_wanted=Decimal("500000.00"),
        tenure_years=1,
        city_tier=1,
        member_ids=[str(mem.id)],
        status="submitted",
    )
    db_session.add(req)
    db_session.flush()

    sugg = suggest_plan(
        db_session,
        tenant.id,
        user.id,
        req.id,
        InsPlanSuggestRequest(plan_id=plan.id),
    )
    assert sugg.valid_until is not None
    assert sugg.valid_until > utcnow_naive() + timedelta(days=29)

    # Expire the suggestion and confirm portal response is blocked with 400
    sugg.valid_until = utcnow_naive() - timedelta(hours=1)
    db_session.flush()
    with pytest.raises(HTTPException) as exc:
        respond_to_suggestion(db_session, tenant.id, contact.id, uuid.uuid4(), sugg.id, "interested")
    assert exc.value.status_code == 400
    assert "expired" in exc.value.detail.lower()


def test_day3_models_and_constraints(db_session):
    tenant = Tenant(id=uuid.uuid4(), name="Day3 Models Insurer", industry="insurance_agencies", business_type=None, status="Active")
    db_session.add(tenant)
    db_session.flush()
    cust = InsCustomer(id=uuid.uuid4(), tenant_id=tenant.id, full_name="Buyer", phone="9800000022")
    plan = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="Gold",
        plan_code="GOLD-D3",
        plan_type="individual",
        status="active",
        sum_insured_options=[500000],
        tenure_options=[1],
        is_active=True,
    )
    db_session.add_all([cust, plan])
    db_session.flush()

    prop = InsProposal(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        proposal_number="INSP-2026-0001",
        customer_id=cust.id,
        plan_id=plan.id,
        base_payable=Decimal("10000.00"),
        loading_percent=Decimal("10.00"),
        loading_amount=Decimal("1000.00"),
        final_payable=Decimal("11000.00"),
        underwriting_status="approved",
    )
    db_session.add(prop)
    db_session.flush()

    pol = InsPolicy(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_number="POL-2026-0001",
        proposal_id=prop.id,
        customer_id=cust.id,
        plan_id=plan.id,
        sum_insured=Decimal("500000.00"),
        remaining_sum_insured=Decimal("500000.00"),
        total_premium=Decimal("11000.00"),
        status="active",
        payment_status="verified",
    )
    db_session.add(pol)
    db_session.flush()

    pm = InsPolicyMember(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=pol.id,
        full_name="Buyer",
        relation="self",
        dob=date(1990, 1, 1),
        conditions_snapshot=[],
    )
    pay = InsPolicyPayment(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=pol.id,
        amount=Decimal("11000.00"),
        payment_mode="NEFT",
        reference_number="UTR123456",
        verification_status="verified",
    )
    db_session.add_all([pm, pay])
    db_session.flush()

    claim = InsClaim(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        claim_number="CLM-2026-0001",
        policy_id=pol.id,
        policy_member_id=pm.id,
        claim_type="reimbursement",
        diagnosis="Appendicitis",
        admission_date=date(2026, 12, 10),
        claimed_amount=Decimal("45000.00"),
        status="submitted",
    )
    db_session.add(claim)
    db_session.flush()
    hist = InsClaimStatusHistory(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        claim_id=claim.id,
        from_status=None,
        to_status="submitted",
        note="Initial claim submission",
    )
    db_session.add(hist)
    db_session.flush()

    # Duplicate policy for same proposal violates uq_ins_policies_proposal_active
    dup_pol = InsPolicy(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_number="POL-2026-0002",
        proposal_id=prop.id,
        customer_id=cust.id,
        plan_id=plan.id,
        sum_insured=Decimal("500000.00"),
        remaining_sum_insured=Decimal("500000.00"),
        total_premium=Decimal("11000.00"),
    )
    db_session.add(dup_pol)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_day3_rbac_permissions_seeded(db_session):
    seed_roles_data(db_session)
    seed_permissions_data(db_session)
    seed_role_permissions_data(db_session)

    def _perms_for(role_name: str) -> set[str]:
        role = db_session.query(Role).filter(Role.name == role_name).first()
        assert role is not None
        rows = (
            db_session.query(Permission.name)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .filter(RolePermission.role_id == role.id)
            .all()
        )
        return {r[0] for r in rows}

    assert {"ins_proposal.view", "ins_proposal.create", "ins_underwriting.decide", "ins_policy.verify_payment", "ins_claim.adjudicate"}.issubset(
        _perms_for("Tenant Admin")
    )
    assert {"ins_underwriting.view", "ins_underwriting.decide", "ins_claim.adjudicate"}.issubset(_perms_for("underwriter"))
    sales_perms = _perms_for("sales_agent")
    assert {"ins_proposal.view", "ins_proposal.create", "ins_proposal.update", "ins_policy.create", "ins_claim.create"}.issubset(sales_perms)
    assert "ins_underwriting.decide" not in sales_perms
