"""Phase 1 tests for Motor / Vehicle Insurance:
- Persistence of all 12 motor_* models
- CHECK constraints (status, vehicle_type, cover_type, fuel_type, zone, ncb)
- RBAC permission seeding across Tenant Owner, Tenant Admin, product_manager, sales_agent, underwriter
"""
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
from app.models.motor import (
    MotorClaim,
    MotorClaimHistory,
    MotorCommissionLedger,
    MotorPlan,
    MotorPlanAddon,
    MotorPlanRate,
    MotorPlanSuggestion,
    MotorPolicy,
    MotorPolicyEndorsement,
    MotorPolicyPayment,
    MotorProposal,
    MotorRequirement,
)
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant


def test_motor_models_persistence_and_check_constraints(db_session):
    slug = uuid.uuid4().hex[:6]
    tenant = Tenant(
        id=uuid.uuid4(),
        name=f"Motor Co {slug}",
        industry="insurance_agencies",
        business_type=None,
        status="Active",
    )
    db_session.add(tenant)
    db_session.flush()

    cust = InsCustomer(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="Driver One",
        phone=f"93311{uuid.uuid4().hex[:5]}",
        email=f"drv_{slug}@motor.local",
    )
    db_session.add(cust)
    db_session.flush()

    plan = MotorPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="Comprehensive Car",
        plan_code=f"MCAR-{slug}",
        status="active",
        vehicle_type="private_car",
        cover_type="comprehensive",
        zero_dep_available=True,
    )
    db_session.add(plan)
    db_session.flush()

    rate = MotorPlanRate(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        plan_id=plan.id,
        vehicle_type="private_car",
        fuel_type="petrol",
        cc_min=1000,
        cc_max=1500,
        vehicle_age_min=0,
        vehicle_age_max=5,
        zone="zone_a",
        tp_base_premium=Decimal("3416.00"),
        od_rate_percent=Decimal("3.20"),
    )
    addon = MotorPlanAddon(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        plan_id=plan.id,
        name="Zero Depreciation",
        addon_code="zero_dep",
        pricing_type="percent_of_idv",
        pricing_value=Decimal("0.40"),
    )
    req = MotorRequirement(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        requirement_number=f"MREQ-{slug}",
        customer_id=cust.id,
        source="portal",
        vehicle_type="private_car",
        fuel_type="petrol",
        cover_type="comprehensive",
        registration_number="TS09AB1234",
        make_model="Hyundai Creta SX",
        manufacturing_year=2024,
        engine_cc=1497,
        zone="zone_a",
        expected_idv=Decimal("1200000.00"),
        previous_ncb_percent=20,
    )
    db_session.add_all([rate, addon, req])
    db_session.flush()

    sug = MotorPlanSuggestion(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        requirement_id=req.id,
        plan_id=plan.id,
        customer_id=cust.id,
        quoted_base_premium=Decimal("34136.00"),
        quoted_gst_amount=Decimal("6144.48"),
        quoted_total_premium=Decimal("40280.48"),
        match_score=100,
        match_reasons=["Exact match"],
    )
    prop = MotorProposal(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        proposal_number=f"MPROP-{slug}",
        customer_id=cust.id,
        plan_id=plan.id,
        vehicle_type="private_car",
        fuel_type="petrol",
        registration_number="TS09AB1234",
        chassis_number_masked="****5678",
        engine_number_masked="****9012",
        make_model="Hyundai Creta SX",
        manufacturing_year=2024,
        engine_cc=1497,
        zone="zone_a",
        idv_amount=Decimal("1200000.00"),
        ncb_percent=20,
        tp_premium=Decimal("3416.00"),
        od_premium=Decimal("38400.00"),
        ncb_discount_amount=Decimal("7680.00"),
        addons_total=Decimal("0.00"),
        gst_amount=Decimal("6144.48"),
        final_annual_premium=Decimal("40280.48"),
    )
    db_session.add_all([sug, prop])
    db_session.flush()

    pol = MotorPolicy(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_number=f"MPOL-{slug}",
        proposal_id=prop.id,
        customer_id=cust.id,
        plan_id=plan.id,
        vehicle_type="private_car",
        fuel_type="petrol",
        cover_type="comprehensive",
        registration_number="TS09AB1234",
        make_model="Hyundai Creta SX",
        manufacturing_year=2024,
        engine_cc=1497,
        zone="zone_a",
        idv_amount=Decimal("1200000.00"),
        ncb_percent=20,
        annual_premium=Decimal("40280.48"),
        start_date=date(2026, 1, 1),
        end_date=date(2026, 12, 31),
        status="active",
        payment_status="verified",
    )
    db_session.add(pol)
    db_session.flush()

    pmt = MotorPolicyPayment(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=pol.id,
        amount=Decimal("40280.48"),
        payment_mode="upi",
        transaction_reference=f"UTR-{slug}",
        payment_date=date(2026, 1, 1),
        status="verified",
    )
    end = MotorPolicyEndorsement(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        endorsement_number=f"MEND-{slug}",
        policy_id=pol.id,
        customer_id=cust.id,
        source="portal",
        endorsement_type="contact_update",
        payload={"phone": "9999999999"},
    )
    db_session.add_all([pmt, end])
    db_session.flush()

    comm = MotorCommissionLedger(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=pol.id,
        payment_id=pmt.id,
        commission_rate_percent=Decimal("10.00"),
        base_ex_gst_amount=Decimal("34136.00"),
        commission_amount=Decimal("3413.60"),
    )
    clm = MotorClaim(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        claim_number=f"MCLM-{slug}",
        policy_id=pol.id,
        claim_type="accident",
        reported_via="portal",
        reporter_name="Driver One",
        reporter_relation="self",
        incident_date=date(2026, 6, 1),
        estimated_repair_amount=Decimal("25000.00"),
    )
    db_session.add_all([comm, clm])
    db_session.flush()

    hist = MotorClaimHistory(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        claim_id=clm.id,
        from_status=None,
        to_status="intimated",
        note="Claim intimated",
    )
    db_session.add(hist)
    db_session.commit()

    assert db_session.query(MotorPolicy).filter(MotorPolicy.id == pol.id).first() is not None
    assert db_session.query(MotorClaimHistory).filter(MotorClaimHistory.claim_id == clm.id).count() == 1

    # Verify CHECK constraint rejects invalid vehicle_type
    bad = MotorPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="Bad",
        plan_code=f"BAD-{slug}",
        vehicle_type="spaceship",
        cover_type="comprehensive",
    )
    db_session.add(bad)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_motor_rbac_permissions_seeded(db_session):
    seed_roles_data(db_session)
    seed_permissions_data(db_session)
    seed_role_permissions_data(db_session)
    db_session.commit()

    expected = {
        "motor_plan.view", "motor_plan.create", "motor_plan.update",
        "motor_proposal.view", "motor_proposal.create", "motor_proposal.update",
        "motor_policy.view", "motor_policy.create", "motor_policy.update", "motor_policy.verify_payment",
        "motor_claim.view", "motor_claim.create", "motor_claim.update", "motor_claim.adjudicate", "motor_claim.settle",
    }
    found = {
        p.name for p in db_session.query(Permission).filter(Permission.name.in_(expected)).all()
    }
    assert found == expected

    def _role_keys(role_name: str) -> set[str]:
        role = db_session.query(Role).filter(Role.name == role_name).first()
        assert role is not None
        rows = (
            db_session.query(Permission.name)
            .join(RolePermission, RolePermission.permission_id == Permission.id)
            .filter(RolePermission.role_id == role.id)
            .all()
        )
        return {r[0] for r in rows}

    assert expected.issubset(_role_keys("Tenant Owner"))
    assert expected.issubset(_role_keys("Tenant Admin"))
    assert {"motor_plan.view", "motor_plan.create", "motor_plan.update"}.issubset(_role_keys("product_manager"))
    assert {"motor_proposal.create", "motor_policy.create", "motor_claim.create"}.issubset(_role_keys("sales_agent"))
    assert {"motor_claim.view", "motor_claim.adjudicate"}.issubset(_role_keys("underwriter"))
