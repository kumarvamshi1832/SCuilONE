"""Phase 1 tests for Personal Accident (PA) Insurance: models, CHECK constraints, and RBAC seeding."""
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
from app.models.personal_accident import (
    PaClaim,
    PaClaimHistory,
    PaPlan,
    PaPlanRate,
    PaPolicy,
    PaPolicyNominee,
    PaProposal,
)
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant


def _base_records(db_session):
    tenant = Tenant(
        id=uuid.uuid4(),
        name=f"PA Co {uuid.uuid4().hex[:6]}",
        industry="insurance_agencies",
        business_type=None,
        status="Active",
    )
    db_session.add(tenant)
    db_session.flush()

    cust = InsCustomer(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="Karan Mehta",
        phone=f"98500{uuid.uuid4().hex[:5]}",
    )
    db_session.add(cust)
    db_session.flush()

    plan = PaPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="Personal Guard PA",
        plan_code=f"PA-{uuid.uuid4().hex[:6]}",
        status="active",
        min_entry_age=18,
        max_entry_age=65,
        sum_insured_options=[1000000, 2500000],
        gst_percent=Decimal("18.00"),
        ptd_payout_percent=Decimal("100.00"),
        ttd_weekly_percent=Decimal("1.00"),
        ttd_max_weeks=100,
        ppd_schedule={"loss_of_one_eye": 50, "loss_of_thumb": 25},
    )
    db_session.add(plan)
    db_session.flush()
    return tenant, cust, plan


def test_pa_phase1_models_and_persistence(db_session):
    tenant, cust, plan = _base_records(db_session)

    rate = PaPlanRate(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        plan_id=plan.id,
        occupation_class="class_1",
        age_min=18,
        age_max=45,
        sum_insured=Decimal("1000000.00"),
        annual_premium=Decimal("1500.00"),
    )
    prop = PaProposal(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        proposal_number=f"PAP-{uuid.uuid4().hex[:6]}",
        customer_id=cust.id,
        plan_id=plan.id,
        occupation_class="class_1",
        occupation_description="Software Engineer",
        sum_insured=Decimal("1000000.00"),
        base_annual_premium=Decimal("1500.00"),
        final_annual_premium=Decimal("1770.00"),
        underwriting_status="approved",
        customer_acceptance_status="accepted",
    )
    db_session.add_all([rate, prop])
    db_session.flush()

    pol = PaPolicy(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_number=f"PAPOL-{uuid.uuid4().hex[:6]}",
        proposal_id=prop.id,
        customer_id=cust.id,
        plan_id=plan.id,
        occupation_class="class_1",
        sum_insured=Decimal("1000000.00"),
        annual_premium=Decimal("1770.00"),
        ptd_payout_percent=Decimal("100.00"),
        ttd_weekly_percent=Decimal("1.00"),
        ttd_max_weeks=100,
        ppd_schedule={"loss_of_one_eye": 50},
        start_date=date(2026, 1, 1),
        end_date=date(2027, 1, 1),
        status="active",
        payment_status="verified",
    )
    db_session.add(pol)
    db_session.flush()

    nom = PaPolicyNominee(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=pol.id,
        full_name="Sneha Mehta",
        relation="spouse",
        share_percent=Decimal("100.00"),
        bank_account_masked="****5678",
    )
    claim = PaClaim(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        claim_number=f"PACLM-{uuid.uuid4().hex[:6]}",
        policy_id=pol.id,
        claim_type="ppd",
        reported_via="portal",
        reporter_name="Karan Mehta",
        reporter_relation="self",
        accident_date=date(2026, 5, 10),
        injury_code="loss_of_one_eye",
        payout_amount=Decimal("500000.00"),
        status="intimated",
    )
    db_session.add_all([nom, claim])
    db_session.flush()

    db_session.add(
        PaClaimHistory(
            id=uuid.uuid4(),
            tenant_id=tenant.id,
            claim_id=claim.id,
            from_status=None,
            to_status="intimated",
            note="Claim intimated",
        )
    )
    db_session.commit()

    assert db_session.query(PaPolicy).filter(PaPolicy.id == pol.id).first().status == "active"
    assert db_session.query(PaPolicyNominee).filter(PaPolicyNominee.policy_id == pol.id).count() == 1
    assert db_session.query(PaClaimHistory).filter(PaClaimHistory.claim_id == claim.id).count() == 1


def test_pa_phase1_check_constraints(db_session):
    tenant, cust, plan = _base_records(db_session)

    # Invalid plan status
    with pytest.raises(IntegrityError):
        db_session.add(
            PaPlan(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                name="Bad",
                plan_code=f"BAD-{uuid.uuid4().hex[:4]}",
                status="bogus",
            )
        )
        db_session.flush()
    db_session.rollback()

    # Invalid occupation class
    with pytest.raises(IntegrityError):
        db_session.add(
            PaPlanRate(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                plan_id=plan.id,
                occupation_class="class_99",
                age_min=18,
                age_max=40,
                sum_insured=Decimal("1000000.00"),
                annual_premium=Decimal("1500.00"),
            )
        )
        db_session.flush()
    db_session.rollback()

    # Invalid claim_type
    prop = PaProposal(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        proposal_number=f"PAP-{uuid.uuid4().hex[:6]}",
        customer_id=cust.id,
        plan_id=plan.id,
        occupation_class="class_1",
        sum_insured=Decimal("1000000.00"),
        base_annual_premium=Decimal("1500.00"),
        final_annual_premium=Decimal("1770.00"),
    )
    db_session.add(prop)
    db_session.flush()
    pol = PaPolicy(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_number=f"PAPOL-{uuid.uuid4().hex[:6]}",
        proposal_id=prop.id,
        customer_id=cust.id,
        plan_id=plan.id,
        occupation_class="class_1",
        sum_insured=Decimal("1000000.00"),
        annual_premium=Decimal("1770.00"),
        start_date=date(2026, 1, 1),
        end_date=date(2027, 1, 1),
    )
    db_session.add(pol)
    db_session.flush()

    with pytest.raises(IntegrityError):
        db_session.add(
            PaClaim(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                claim_number=f"PACLM-{uuid.uuid4().hex[:6]}",
                policy_id=pol.id,
                claim_type="invalid_type",
                reported_via="walk_in",
                reporter_name="X",
                reporter_relation="self",
                accident_date=date(2026, 5, 10),
            )
        )
        db_session.flush()
    db_session.rollback()


def test_pa_phase1_rbac_seeding(db_session):
    seed_roles_data(db_session)
    seed_permissions_data(db_session)
    seed_role_permissions_data(db_session)

    expected = {
        "pa_plan.view",
        "pa_plan.create",
        "pa_plan.update",
        "pa_proposal.view",
        "pa_proposal.create",
        "pa_proposal.update",
        "pa_policy.view",
        "pa_policy.create",
        "pa_policy.update",
        "pa_policy.verify_payment",
        "pa_claim.view",
        "pa_claim.create",
        "pa_claim.update",
        "pa_claim.adjudicate",
        "pa_claim.settle",
    }
    seeded = {p.name for p in db_session.query(Permission).filter(Permission.name.in_(expected)).all()}
    assert seeded == expected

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

    assert expected.issubset(_role_perms(owner))
    assert "pa_claim.adjudicate" in _role_perms(uw)
    assert "pa_claim.settle" not in _role_perms(uw)
    assert {"pa_proposal.create", "pa_claim.create"}.issubset(_role_perms(agent))
    assert "pa_claim.adjudicate" not in _role_perms(agent)
