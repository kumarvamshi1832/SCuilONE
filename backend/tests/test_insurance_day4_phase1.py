"""Tests for Day 4 Phase 1: riders snapshot, renewals/NCB/grace fields, commission ledger, endorsements & RBAC."""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.database.seed_permissions import seed_permissions_data
from app.database.seed_role_permissions import seed_role_permissions_data
from app.database.seed_roles import seed_roles_data
from app.models.insurance import (
    InsCommissionLedger,
    InsCustomer,
    InsPlan,
    InsPolicy,
    InsPolicyEndorsement,
    InsPolicyPayment,
    InsProposal,
)
from app.models.permission import Permission
from app.models.role import Role
from app.models.role_permission import RolePermission
from app.models.tenant import Tenant


def test_day4_phase1_models_and_constraints(db_session):
    tenant = Tenant(
        id=uuid.uuid4(),
        name="Day4 Models Insurer",
        industry="insurance_agencies",
        business_type=None,
        status="Active",
    )
    db_session.add(tenant)
    db_session.flush()

    cust = InsCustomer(id=uuid.uuid4(), tenant_id=tenant.id, full_name="Ravi Sharma", phone="9800000041")
    plan = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="Gold Floater",
        plan_code="GOLD-D4",
        plan_type="family_floater",
        status="active",
        sum_insured_options=[500000],
        tenure_options=[1],
        is_active=True,
    )
    db_session.add_all([cust, plan])
    db_session.flush()

    riders_snap = [{"rider_code": "room_rent_waiver", "rider_name": "Room Rent Waiver", "amount": "2000.00"}]
    prop = InsProposal(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        proposal_number="INSP-D4-0001",
        customer_id=cust.id,
        plan_id=plan.id,
        base_payable=Decimal("20000.00"),
        loading_percent=Decimal("0.00"),
        loading_amount=Decimal("0.00"),
        final_payable=Decimal("20000.00"),
        selected_riders=riders_snap,
        underwriting_status="approved",
    )
    db_session.add(prop)
    db_session.flush()

    pol = InsPolicy(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_number="INSPOL-D4-0001",
        proposal_id=prop.id,
        customer_id=cust.id,
        plan_id=plan.id,
        sum_insured=Decimal("500000.00"),
        remaining_sum_insured=Decimal("500000.00"),
        total_premium=Decimal("20000.00"),
        selected_riders=riders_snap,
        cumulative_bonus_percent=Decimal("10.00"),
        start_date=date(2026, 1, 1),
        end_date=date(2026, 12, 31),
        grace_period_end_date=date(2027, 1, 30),
        status="lapsed",
        payment_status="verified",
    )
    db_session.add(pol)
    db_session.flush()

    pay = InsPolicyPayment(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=pol.id,
        amount=Decimal("20000.00"),
        payment_mode="upi",
        reference_number="UPI-D4-001",
        verification_status="verified",
    )
    db_session.add(pay)
    db_session.flush()

    comm = InsCommissionLedger(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=pol.id,
        payment_id=pay.id,
        commission_type="new",
        premium_amount=Decimal("20000.00"),
        commission_percent=Decimal("15.00"),
        commission_amount=Decimal("3000.00"),
        status="pending",
    )
    db_session.add(comm)
    db_session.flush()

    # Duplicate commission ledger entry for same payment must fail
    dup_comm = InsCommissionLedger(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=pol.id,
        payment_id=pay.id,
        commission_type="new",
        premium_amount=Decimal("20000.00"),
        commission_percent=Decimal("15.00"),
        commission_amount=Decimal("3000.00"),
        status="pending",
    )
    db_session.add(dup_comm)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    # Re-create base objects in fresh transaction to test endorsement constraints
    tenant2 = Tenant(
        id=uuid.uuid4(),
        name="Day4 Endorse Insurer",
        industry="insurance_agencies",
        business_type=None,
        status="Active",
    )
    db_session.add(tenant2)
    db_session.flush()
    cust2 = InsCustomer(id=uuid.uuid4(), tenant_id=tenant2.id, full_name="Priya", phone="9800000042")
    plan2 = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant2.id,
        name="Silver",
        plan_code="SIL-D4",
        plan_type="individual",
        status="active",
        sum_insured_options=[300000],
        tenure_options=[1],
        is_active=True,
    )
    db_session.add_all([cust2, plan2])
    db_session.flush()
    prop2 = InsProposal(
        id=uuid.uuid4(),
        tenant_id=tenant2.id,
        proposal_number="INSP-D4-0002",
        customer_id=cust2.id,
        plan_id=plan2.id,
        base_payable=Decimal("10000.00"),
        loading_percent=Decimal("0.00"),
        loading_amount=Decimal("0.00"),
        final_payable=Decimal("10000.00"),
        underwriting_status="approved",
    )
    db_session.add(prop2)
    db_session.flush()
    pol2 = InsPolicy(
        id=uuid.uuid4(),
        tenant_id=tenant2.id,
        policy_number="INSPOL-D4-0002",
        proposal_id=prop2.id,
        customer_id=cust2.id,
        plan_id=plan2.id,
        sum_insured=Decimal("300000.00"),
        remaining_sum_insured=Decimal("300000.00"),
        total_premium=Decimal("10000.00"),
        status="active",
        payment_status="verified",
    )
    db_session.add(pol2)
    db_session.flush()

    end = InsPolicyEndorsement(
        id=uuid.uuid4(),
        tenant_id=tenant2.id,
        policy_id=pol2.id,
        endorsement_number="INSEND-2026-0001",
        endorsement_type="update_nominee",
        request_data={"nominee_name": "Arjun Sharma", "nominee_relation": "son"},
        pro_rata_premium=Decimal("0.00"),
        status="pending",
    )
    db_session.add(end)
    db_session.flush()
    assert end.endorsement_type == "update_nominee"

    # Duplicate endorsement number per tenant must fail
    dup_end = InsPolicyEndorsement(
        id=uuid.uuid4(),
        tenant_id=tenant2.id,
        policy_id=pol2.id,
        endorsement_number="INSEND-2026-0001",
        endorsement_type="contact_update",
        request_data={"city": "Pune"},
    )
    db_session.add(dup_end)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


def test_day4_rbac_permissions_seeded(db_session):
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

    day4_all = {
        "ins_commission.payout",
        "ins_endorsement.view",
        "ins_endorsement.create",
        "ins_endorsement.decide",
        "ins_analytics.view",
    }
    assert day4_all.issubset(_perms_for("Tenant Owner"))
    assert day4_all.issubset(_perms_for("Tenant Admin"))
    sales_perms = _perms_for("sales_agent")
    assert {"ins_endorsement.view", "ins_endorsement.create"}.issubset(sales_perms)
    assert "ins_commission.payout" not in sales_perms
    assert "ins_endorsement.decide" not in sales_perms
    uw_perms = _perms_for("underwriter")
    assert {"ins_endorsement.view", "ins_analytics.view"}.issubset(uw_perms)
