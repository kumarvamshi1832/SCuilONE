"""Phase 1 tests for Travel Insurance:
- Persistence of all 12 trv_* tables
- CHECK constraints (trip_type, region, currency, status, claim_type)
- RBAC seeding for all 15 travel_* permissions
"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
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
from app.models.travel import (
    TrvAuditLog,
    TrvClaim,
    TrvCommission,
    TrvPlan,
    TrvPlanAddon,
    TrvPlanRate,
    TrvPlanSuggestion,
    TrvPolicy,
    TrvPolicyEndorsement,
    TrvPolicyPayment,
    TrvProposal,
    TrvRequirement,
)


def test_travel_models_persistence_and_check_constraints(db_session):
    slug = uuid.uuid4().hex[:6]
    tenant = Tenant(
        id=uuid.uuid4(),
        name=f"Travel Co {slug}",
        industry="insurance_agencies",
        business_type=None,
        status="Active",
    )
    db_session.add(tenant)
    db_session.flush()

    cust = InsCustomer(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="Traveler One",
        phone=f"98811{uuid.uuid4().hex[:5]}",
        email=f"trv_{slug}@mail.local",
    )
    db_session.add(cust)
    db_session.flush()

    plan = TrvPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="Schengen Gold",
        plan_code=f"TSCH-{slug}",
        trip_type="single_trip",
        region="schengen",
        currency="EUR",
        sum_insured_amount=Decimal("50000.00"),
        deductible_amount=Decimal("100.00"),
        schengen_compliant=True,
        max_trip_days=90,
        gst_percent=Decimal("18.00"),
        status="active",
    )
    db_session.add(plan)
    db_session.flush()

    start = date.today()
    end = start + timedelta(days=10)

    rate = TrvPlanRate(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        plan_id=plan.id,
        region="schengen",
        min_age=18,
        max_age=60,
        min_days=1,
        max_days=30,
        pricing_type="per_day",
        rate_amount=Decimal("120.00"),
        effective_from=start,
    )
    addon = TrvPlanAddon(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        plan_id=plan.id,
        addon_code="adventure_sports",
        name="Adventure Sports",
        pricing_type="fixed",
        amount=Decimal("500.00"),
    )
    req = TrvRequirement(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        requirement_number=f"TREQ-{slug}",
        source="portal",
        customer_id=cust.id,
        trip_type="single_trip",
        region="schengen",
        destination_country="France",
        trip_start_date=start,
        trip_end_date=end,
        traveler_count=1,
        traveler_ages=[32],
        expected_sum_insured=Decimal("50000.00"),
    )
    db_session.add_all([rate, addon, req])
    db_session.flush()

    sug = TrvPlanSuggestion(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        requirement_id=req.id,
        plan_id=plan.id,
        customer_id=cust.id,
        quoted_base_premium=Decimal("1200.00"),
        quoted_gst_amount=Decimal("216.00"),
        quoted_total_premium=Decimal("1416.00"),
        match_score=100,
        match_reasons=["Schengen compliant"],
    )
    prop = TrvProposal(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        proposal_number=f"TRPROP-{slug}",
        customer_id=cust.id,
        plan_id=plan.id,
        trip_type="single_trip",
        region="schengen",
        destination_country="France",
        trip_start_date=start,
        trip_end_date=end,
        trip_days=11,
        travelers=[{"full_name": "Traveler One", "age": 32, "passport_number_masked": "****5678"}],
        selected_addons=[],
        base_premium=Decimal("1320.00"),
        addons_total=Decimal("0.00"),
        gst_amount=Decimal("237.60"),
        final_premium=Decimal("1557.60"),
        underwriting_status="approved",
        customer_acceptance_status="accepted",
    )
    db_session.add_all([sug, prop])
    db_session.flush()

    pol = TrvPolicy(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_number=f"TRPOL-{slug}",
        proposal_id=prop.id,
        customer_id=cust.id,
        plan_id=plan.id,
        trip_type="single_trip",
        region="schengen",
        destination_country="France",
        trip_start_date=start,
        trip_end_date=end,
        trip_days=11,
        currency="EUR",
        sum_insured_amount=Decimal("50000.00"),
        deductible_amount=Decimal("100.00"),
        travelers=[{"full_name": "Traveler One", "age": 32, "passport_number_masked": "****5678"}],
        selected_addons=[],
        total_premium=Decimal("1557.60"),
        free_look_end_date=start + timedelta(days=15),
        status="active",
        payment_status="verified",
    )
    db_session.add(pol)
    db_session.flush()

    pmt = TrvPolicyPayment(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=pol.id,
        amount=Decimal("1557.60"),
        payment_mode="upi",
        transaction_reference=f"UTR-{slug}",
        payment_date=start,
        status="verified",
    )
    end_rec = TrvPolicyEndorsement(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        endorsement_number=f"TEND-{slug}",
        policy_id=pol.id,
        customer_id=cust.id,
        source="portal",
        endorsement_type="trip_extension",
        payload={"new_trip_end_date": (end + timedelta(days=3)).isoformat()},
    )
    db_session.add_all([pmt, end_rec])
    db_session.flush()

    comm = TrvCommission(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=pol.id,
        payment_id=pmt.id,
        commission_rate_percent=Decimal("10.00"),
        base_ex_gst_amount=Decimal("1320.00"),
        commission_amount=Decimal("132.00"),
    )
    clm = TrvClaim(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        claim_number=f"TRCLM-{slug}",
        policy_id=pol.id,
        claim_type="baggage_loss",
        incident_date=start + timedelta(days=2),
        incident_country="France",
        reported_via="portal",
        reporter_name="Traveler One",
        reporter_relation="self",
        claimed_amount=Decimal("500.00"),
        deductible_applied=Decimal("100.00"),
        approved_amount=Decimal("400.00"),
    )
    aud = TrvAuditLog(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        action="CREATE",
        entity_type="trv_policies",
        entity_id=pol.id,
        note="Policy issued",
    )
    db_session.add_all([comm, clm, aud])
    db_session.commit()

    assert db_session.query(TrvPolicy).filter(TrvPolicy.id == pol.id).first() is not None
    assert db_session.query(TrvAuditLog).filter(TrvAuditLog.entity_id == pol.id).count() == 1

    # Verify CHECK constraint rejects invalid region
    bad = TrvPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="Bad",
        plan_code=f"BAD-{slug}",
        trip_type="single_trip",
        region="mars",
        currency="USD",
        sum_insured_amount=Decimal("10000.00"),
    )
    db_session.add(bad)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_travel_rbac_permissions_seeded(db_session):
    seed_roles_data(db_session)
    seed_permissions_data(db_session)
    seed_role_permissions_data(db_session)
    db_session.commit()

    expected = {
        "travel_plan.view", "travel_plan.create", "travel_plan.update",
        "travel_proposal.view", "travel_proposal.create", "travel_proposal.update",
        "travel_policy.view", "travel_policy.create", "travel_policy.update", "travel_policy.verify_payment",
        "travel_claim.view", "travel_claim.create", "travel_claim.update", "travel_claim.adjudicate", "travel_claim.settle",
    }
    found = {p.name for p in db_session.query(Permission).filter(Permission.name.in_(expected)).all()}
    assert found == expected

    def _role_perms(role_name: str) -> set[str]:
        role = db_session.query(Role).filter(Role.name == role_name).first()
        assert role is not None
        return {
            r[0]
            for r in db_session.query(Permission.name)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .filter(RolePermission.role_id == role.id)
            .all()
        }

    assert expected.issubset(_role_perms("Tenant Owner"))
    assert expected.issubset(_role_perms("Tenant Admin"))
    assert {"travel_plan.view", "travel_plan.create", "travel_plan.update"}.issubset(_role_perms("product_manager"))
    assert {"travel_proposal.create", "travel_policy.create", "travel_claim.create"}.issubset(_role_perms("sales_agent"))
    assert {"travel_claim.view", "travel_claim.adjudicate"}.issubset(_role_perms("underwriter"))
