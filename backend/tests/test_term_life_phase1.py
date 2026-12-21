"""Phase 1 tests for Term Life / Death Insurance: models, CHECK constraints, and RBAC seeding."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.insurance import InsCustomer
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant
from app.models.term_life import (
    TlDeathClaim,
    TlDeathClaimHistory,
    TlPlan,
    TlPlanRate,
    TlPlanRider,
    TlPolicy,
    TlPolicyNominee,
    TlProposal,
)


def _base_records(db_session):
    tenant = Tenant(
        id=uuid.uuid4(),
        name=f"TermLife Co {uuid.uuid4().hex[:6]}",
        industry="insurance_agencies",
        business_type=None,
        status="Active",
    )
    db_session.add(tenant)
    db_session.flush()

    cust = InsCustomer(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="Arjun Rao",
        phone=f"98000{uuid.uuid4().hex[:5]}",
    )
    db_session.add(cust)
    db_session.flush()

    plan = TlPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="SecureTerm Shield",
        plan_code=f"TL-{uuid.uuid4().hex[:6]}",
        status="active",
        term_min_years=5,
        term_max_years=40,
        min_entry_age=18,
        max_entry_age=65,
        sum_assured_options=[5000000, 10000000],
        gst_percent=Decimal("18.00"),
        suicide_clause_months=12,
        contestability_years=3,
    )
    db_session.add(plan)
    db_session.flush()
    return tenant, cust, plan


def test_term_life_phase1_models_and_persistence(db_session):
    tenant, cust, plan = _base_records(db_session)

    rate = TlPlanRate(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        plan_id=plan.id,
        age_min=25,
        age_max=35,
        gender="male",
        is_smoker=False,
        term_years=20,
        sum_assured=Decimal("10000000.00"),
        annual_premium=Decimal("12500.00"),
    )
    rider = TlPlanRider(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        plan_id=plan.id,
        name="Accidental Death Benefit",
        rider_code="accidental_death",
        payout_type="fixed",
        payout_value=Decimal("2500000.00"),
        premium_type="fixed",
        premium_value=Decimal("1200.00"),
        is_mandatory=False,
    )
    prop = TlProposal(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        proposal_number=f"TLP-{uuid.uuid4().hex[:6]}",
        customer_id=cust.id,
        plan_id=plan.id,
        term_years=20,
        sum_assured=Decimal("10000000.00"),
        is_smoker=False,
        base_annual_premium=Decimal("12500.00"),
        riders_total=Decimal("1200.00"),
        loading_percent=Decimal("0.00"),
        loading_amount=Decimal("0.00"),
        final_annual_premium=Decimal("13700.00"),
        underwriting_status="approved",
        customer_acceptance_status="accepted",
    )
    db_session.add_all([rate, rider, prop])
    db_session.flush()

    pol = TlPolicy(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_number=f"TLPOL-{uuid.uuid4().hex[:6]}",
        proposal_id=prop.id,
        customer_id=cust.id,
        plan_id=plan.id,
        sum_assured=Decimal("10000000.00"),
        term_years=20,
        annual_premium=Decimal("13700.00"),
        start_date=date(2026, 1, 1),
        end_date=date(2046, 1, 1),
        effective_or_revival_date=date(2026, 1, 1),
        status="active",
        payment_status="verified",
    )
    db_session.add(pol)
    db_session.flush()

    nominee = TlPolicyNominee(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=pol.id,
        full_name="Meera Rao",
        relation="spouse",
        share_percent=Decimal("100.00"),
        bank_account_masked="XXXX1234",
        bank_ifsc="HDFC0000123",
        bank_verified=True,
    )
    claim = TlDeathClaim(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        claim_number=f"TLC-{uuid.uuid4().hex[:6]}",
        policy_id=pol.id,
        reported_via="portal",
        reporter_name="Meera Rao",
        reporter_relation="spouse",
        cause_of_death="natural",
        date_of_death=date(2026, 12, 1),
        status="intimated",
    )
    db_session.add_all([nominee, claim])
    db_session.flush()

    hist = TlDeathClaimHistory(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        claim_id=claim.id,
        from_status=None,
        to_status="intimated",
        note="Claim intimated",
    )
    db_session.add(hist)
    db_session.commit()

    assert db_session.query(TlPolicy).filter(TlPolicy.id == pol.id).first().status == "active"
    assert db_session.query(TlPolicyNominee).filter(TlPolicyNominee.policy_id == pol.id).count() == 1
    assert db_session.query(TlDeathClaimHistory).filter(TlDeathClaimHistory.claim_id == claim.id).count() == 1


def test_term_life_phase1_check_constraints(db_session):
    tenant, cust, plan = _base_records(db_session)

    # Invalid plan status
    with pytest.raises(IntegrityError):
        db_session.add(
            TlPlan(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                name="Bad Plan",
                plan_code=f"BAD-{uuid.uuid4().hex[:4]}",
                status="invalid_status",
            )
        )
        db_session.flush()
    db_session.rollback()

    # Invalid rate gender
    with pytest.raises(IntegrityError):
        db_session.add(
            TlPlanRate(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                plan_id=plan.id,
                age_min=25,
                age_max=30,
                gender="unknown",
                is_smoker=False,
                term_years=10,
                sum_assured=Decimal("5000000.00"),
                annual_premium=Decimal("5000.00"),
            )
        )
        db_session.flush()
    db_session.rollback()

    # Invalid rider code
    with pytest.raises(IntegrityError):
        db_session.add(
            TlPlanRider(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                plan_id=plan.id,
                name="Bad Rider",
                rider_code="bad_rider",
                payout_type="fixed",
                payout_value=Decimal("1000.00"),
                premium_type="fixed",
                premium_value=Decimal("100.00"),
            )
        )
        db_session.flush()
    db_session.rollback()

    # Invalid nominee share_percent (> 100)
    prop = TlProposal(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        proposal_number=f"TLP-{uuid.uuid4().hex[:6]}",
        customer_id=cust.id,
        plan_id=plan.id,
        term_years=10,
        sum_assured=Decimal("5000000.00"),
        base_annual_premium=Decimal("5000.00"),
        final_annual_premium=Decimal("5000.00"),
        underwriting_status="approved",
    )
    db_session.add(prop)
    db_session.flush()
    pol = TlPolicy(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_number=f"TLPOL-{uuid.uuid4().hex[:6]}",
        proposal_id=prop.id,
        customer_id=cust.id,
        plan_id=plan.id,
        sum_assured=Decimal("5000000.00"),
        term_years=10,
        annual_premium=Decimal("5000.00"),
        start_date=date(2026, 1, 1),
        end_date=date(2036, 1, 1),
        effective_or_revival_date=date(2026, 1, 1),
    )
    db_session.add(pol)
    db_session.flush()

    with pytest.raises(IntegrityError):
        db_session.add(
            TlPolicyNominee(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                policy_id=pol.id,
                full_name="Too Much",
                relation="spouse",
                share_percent=Decimal("120.00"),
            )
        )
        db_session.flush()
    db_session.rollback()


def test_term_life_phase1_rbac_seeding(db_session):
    seed_roles_data(db_session)
    seed_permissions_data(db_session)
    seed_role_permissions_data(db_session)

    expected_perms = {
        "tl_plan.view",
        "tl_plan.create",
        "tl_plan.update",
        "tl_proposal.view",
        "tl_proposal.create",
        "tl_proposal.update",
        "tl_underwriting.view",
        "tl_underwriting.decide",
        "tl_policy.view",
        "tl_policy.create",
        "tl_policy.update",
        "tl_policy.verify_payment",
        "tl_claim.view",
        "tl_claim.create",
        "tl_claim.update",
        "tl_claim.adjudicate",
        "tl_claim.settle",
        "portal_user.manage_status",
    }
    seeded = {p.name for p in db_session.query(Permission).filter(Permission.name.in_(expected_perms)).all()}
    assert seeded == expected_perms

    owner = db_session.query(Role).filter(Role.name == "Tenant Owner").first()
    uw = db_session.query(Role).filter(Role.name == "underwriter").first()
    agent = db_session.query(Role).filter(Role.name == "sales_agent").first()

    def _role_perms(role_obj):
        rows = (
            db_session.query(Permission.name)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .filter(RolePermission.role_id == role_obj.id)
            .all()
        )
        return {r[0] for r in rows}

    assert expected_perms.issubset(_role_perms(owner))
    assert {"tl_underwriting.decide", "tl_claim.adjudicate"}.issubset(_role_perms(uw))
    assert "tl_claim.settle" not in _role_perms(uw)
    assert {"tl_proposal.create", "tl_claim.create"}.issubset(_role_perms(agent))
    assert "tl_underwriting.decide" not in _role_perms(agent)
