"""Tests for Day 4 Review Fixes:
1. Commission calculated on proportional ex-GST premium & effective_from/effective_to window.
2. ICU cap applied in evaluate_claim_rules (icu_rent_per_day, icu_days, missing-ICU warning).
3. is_accident waives initial waiting period only (PED & specific disease still block).
4. Exclusions matched as whole words, case-insensitive (no false substring match).
"""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal

from app.models.agency import Agency, CompanyAgencyConnection
from app.models.insurance import (
    InsAgencyPlanCommission,
    InsCommissionLedger,
    InsCustomer,
    InsPlan,
    InsPolicy,
    InsPolicyMember,
    InsPolicyPayment,
    InsProposal,
)
from app.models.tenant import Tenant
from app.models.user import User
from app.schemas.insurance_day3 import InsPolicyPaymentVerifyRequest
from app.services.insurance_claim_service import evaluate_claim_rules
from app.services.insurance_policy_service import verify_policy_payment


def _make_claim_policy_and_member(
    *,
    exclusions=None,
    icu_cap_percent=Decimal("2.00"),
    room_rent_cap_percent=Decimal("1.00"),
    initial_waiting_days=30,
    ped_waiting_months=24,
    specific_disease_waiting_months=12,
    start_date=date(2026, 1, 1),
    end_date=date(2026, 12, 31),
    sum_insured=Decimal("500000.00"),
    proportionate_deduction=True,
):
    pol = InsPolicy(
        id=uuid.uuid4(),
        tenant_id=uuid.uuid4(),
        policy_number="INSPOL-FIX-001",
        proposal_id=uuid.uuid4(),
        customer_id=uuid.uuid4(),
        plan_id=uuid.uuid4(),
        sum_insured=sum_insured,
        remaining_sum_insured=sum_insured,
        total_premium=Decimal("11800.00"),
        loading_percent=Decimal("0.00"),
        exclusions=exclusions or [],
        selected_riders=[],
        deductible_amount=Decimal("0.00"),
        sub_limits={},
        copay_percent=Decimal("0.00"),
        copay_from_age=None,
        room_rent_cap_percent=room_rent_cap_percent,
        icu_cap_percent=icu_cap_percent,
        proportionate_deduction=proportionate_deduction,
        initial_waiting_days=initial_waiting_days,
        ped_waiting_months=ped_waiting_months,
        specific_disease_waiting_months=specific_disease_waiting_months,
        start_date=start_date,
        end_date=end_date,
        status="active",
        payment_status="verified",
        is_free_look_cancel=False,
    )
    member = InsPolicyMember(
        id=uuid.uuid4(),
        tenant_id=pol.tenant_id,
        policy_id=pol.id,
        full_name="Ravi Sharma",
        relation="self",
        dob=date(1988, 5, 14),
        gender="male",
        is_smoker=False,
        conditions_snapshot=[],
    )
    return pol, member


# ─── Fix 1: Commission ex-GST (partial payment) & effective date window ───────
def test_commission_ex_gst_partial_and_effective_window(db_session):
    tenant = Tenant(
        id=uuid.uuid4(),
        name="Fix1 Insurer",
        industry="Insurance Agencies",
        business_type=None,
        status="Active",
    )
    db_session.add(tenant)
    db_session.flush()

    user = User(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        email=f"fin-{uuid.uuid4().hex[:6]}@example.com",
        password="h",
        full_name="Finance",
        status="Active",
    )
    db_session.add(user)

    agency = Agency(
        id=uuid.uuid4(),
        agency_code=f"AGY-{uuid.uuid4().hex[:6].upper()}",
        legal_name="Apex Brokers Pvt Ltd",
        display_name="Apex Brokers",
        primary_contact_name="Meera",
        verified_email=f"meera-{uuid.uuid4().hex[:4]}@apex.local",
        verified_phone="9876543210",
        status="Active",
    )
    db_session.add(agency)
    db_session.flush()

    conn = CompanyAgencyConnection(
        id=uuid.uuid4(),
        company_tenant_id=tenant.id,
        agency_id=agency.id,
        initiated_by="company",
        status="Active",
    )
    db_session.add(conn)

    plan = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="Care Plus",
        plan_code=f"CARE-{uuid.uuid4().hex[:6].upper()}",
        plan_type="individual",
        status="active",
        sum_insured_options=[500000],
        tenure_options=[1],
        gst_percent=Decimal("18.00"),
        is_active=True,
    )
    db_session.add(plan)
    db_session.flush()

    # Three non-overlapping commission windows: 2025 (5%), 2026 (10%), 2027+ (25%)
    r_2025 = InsAgencyPlanCommission(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        company_agency_connection_id=conn.id,
        plan_id=plan.id,
        first_year_percent=Decimal("5.00"),
        renewal_percent=Decimal("5.00"),
        effective_from=date(2025, 1, 1),
        effective_to=date(2025, 12, 31),
        is_active=True,
    )
    r_2026 = InsAgencyPlanCommission(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        company_agency_connection_id=conn.id,
        plan_id=plan.id,
        first_year_percent=Decimal("10.00"),
        renewal_percent=Decimal("8.00"),
        effective_from=date(2026, 1, 1),
        effective_to=date(2026, 12, 31),
        is_active=True,
    )
    r_2027 = InsAgencyPlanCommission(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        company_agency_connection_id=conn.id,
        plan_id=plan.id,
        first_year_percent=Decimal("25.00"),
        renewal_percent=Decimal("20.00"),
        effective_from=date(2027, 1, 1),
        effective_to=None,
        is_active=True,
    )
    db_session.add_all([r_2025, r_2026, r_2027])

    cust = InsCustomer(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        full_name="Ravi Sharma",
        phone=f"98{uuid.uuid4().int % 100000000:08d}",
        city="Hyderabad",
        state="Telangana",
        city_tier=1,
    )
    db_session.add(cust)
    db_session.flush()

    prop = InsProposal(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        proposal_number=f"INSP-{uuid.uuid4().hex[:8].upper()}",
        customer_id=cust.id,
        plan_id=plan.id,
        agency_id=agency.id,
        base_payable=Decimal("11800.00"),
        loading_percent=Decimal("0.00"),
        loading_amount=Decimal("0.00"),
        final_payable=Decimal("11800.00"),
        underwriting_status="approved",
    )
    db_session.add(prop)
    db_session.flush()

    pol = InsPolicy(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_number=f"INSPOL-{uuid.uuid4().hex[:8].upper()}",
        proposal_id=prop.id,
        customer_id=cust.id,
        plan_id=plan.id,
        agency_id=agency.id,
        sum_insured=Decimal("500000.00"),
        remaining_sum_insured=Decimal("500000.00"),
        total_premium=Decimal("11800.00"),
        loading_percent=Decimal("0.00"),
        start_date=date(2026, 6, 15),
        end_date=date(2027, 6, 14),
        status="pending_payment",
        payment_status="pending",
    )
    db_session.add(pol)
    db_session.flush()

    # Partial payment (50% = 5900.00 GST-incl -> 5000.00 ex-GST) on 2026-06-15 -> must pick r_2026 (10%)
    pay_2026 = InsPolicyPayment(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=pol.id,
        amount=Decimal("5900.00"),
        payment_mode="upi",
        reference_number="UPI-PARTIAL-2026",
        paid_at=datetime(2026, 6, 15, 10, 0, 0),
        verification_status="under_verification",
        recorded_by_user_id=user.id,
    )
    # Payment outside any effective window (2024-12-01) -> must NOT create a ledger row
    pay_out = InsPolicyPayment(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        policy_id=pol.id,
        amount=Decimal("5900.00"),
        payment_mode="upi",
        reference_number="UPI-OUT-2024",
        paid_at=datetime(2024, 12, 1, 10, 0, 0),
        verification_status="under_verification",
        recorded_by_user_id=user.id,
    )
    db_session.add_all([pay_2026, pay_out])
    db_session.flush()

    verify_policy_payment(
        db_session,
        tenant.id,
        user.id,
        pol.id,
        pay_2026.id,
        InsPolicyPaymentVerifyRequest(decision="verified"),
    )
    led = (
        db_session.query(InsCommissionLedger)
        .filter(InsCommissionLedger.payment_id == pay_2026.id)
        .first()
    )
    assert led is not None
    assert led.commission_rule_id == r_2026.id
    assert Decimal(str(led.commission_percent)) == Decimal("10.00")
    assert Decimal(str(led.premium_amount)) == Decimal("5000.00")
    assert Decimal(str(led.commission_amount)) == Decimal("500.00")

    verify_policy_payment(
        db_session,
        tenant.id,
        user.id,
        pol.id,
        pay_out.id,
        InsPolicyPaymentVerifyRequest(decision="verified"),
    )
    led_out = (
        db_session.query(InsCommissionLedger)
        .filter(InsCommissionLedger.payment_id == pay_out.id)
        .first()
    )
    assert led_out is None


# ─── Fix 2: ICU cap & missing-ICU warning ─────────────────────────────────────
def test_icu_cap_deduction_and_missing_warning():
    pol, member = _make_claim_policy_and_member(
        sum_insured=Decimal("500000.00"),
        room_rent_cap_percent=Decimal("1.00"),
        icu_cap_percent=Decimal("2.00"),  # daily ICU cap = 10,000.00
    )

    # Missing icu_rent_per_day -> warning emitted
    res_warn = evaluate_claim_rules(
        pol,
        member,
        diagnosis="Acute pneumonia",
        procedure_category=None,
        is_ped_related=False,
        is_specific_disease=False,
        admission_date=date(2026, 3, 10),
        discharge_date=date(2026, 3, 13),
        room_rent_per_day=Decimal("4000.00"),
        claimed_amount=Decimal("100000.00"),
    )
    bd_warn = res_warn["breakdown"]
    assert bd_warn["icu_missing_warning"] is True
    assert Decimal(str(bd_warn["eligible_icu_rent_per_day"])) == Decimal("10000.00")
    assert any("icu_rent_per_day" in w for w in bd_warn["warnings"])

    # ICU exceeded: 15,000/day for 3 days on 10,000/day cap -> excess = 15,000.00
    res_cap = evaluate_claim_rules(
        pol,
        member,
        diagnosis="Acute pneumonia",
        procedure_category=None,
        is_ped_related=False,
        is_specific_disease=False,
        admission_date=date(2026, 3, 10),
        discharge_date=date(2026, 3, 13),
        room_rent_per_day=Decimal("4000.00"),
        icu_rent_per_day=Decimal("15000.00"),
        icu_days=3,
        claimed_amount=Decimal("100000.00"),
    )
    bd_cap = res_cap["breakdown"]
    assert bd_cap["icu_missing_warning"] is False
    assert Decimal(str(bd_cap["icu_deduction"])) == Decimal("15000.00")
    assert Decimal(str(bd_cap["after_icu"])) == Decimal("85000.00")
    assert res_cap["recommended_payable"] == Decimal("85000.00")


# ─── Fix 3: Accident waives initial waiting period only ───────────────────────
def test_accident_waives_only_initial_waiting_period():
    pol, member = _make_claim_policy_and_member(
        start_date=date(2026, 1, 1),
        end_date=date(2026, 12, 31),
        initial_waiting_days=30,
        ped_waiting_months=24,
        specific_disease_waiting_months=12,
        room_rent_cap_percent=Decimal("0"),
        icu_cap_percent=Decimal("0"),
    )

    # Non-accident on day 4 -> blocked by initial waiting period
    non_acc = evaluate_claim_rules(
        pol,
        member,
        diagnosis="Leg fracture",
        procedure_category=None,
        is_ped_related=False,
        is_specific_disease=False,
        admission_date=date(2026, 1, 5),
        discharge_date=date(2026, 1, 7),
        room_rent_per_day=None,
        claimed_amount=Decimal("40000.00"),
        is_accident=False,
    )
    assert non_acc["eligible"] is False
    assert non_acc["breakdown"]["is_accident"] is False
    assert non_acc["breakdown"]["initial_waiting_waived_for_accident"] is False

    # Accident on day 4 (no PED/specific disease) -> eligible & waived
    acc_ok = evaluate_claim_rules(
        pol,
        member,
        diagnosis="Road accident leg fracture",
        procedure_category=None,
        is_ped_related=False,
        is_specific_disease=False,
        admission_date=date(2026, 1, 5),
        discharge_date=date(2026, 1, 7),
        room_rent_per_day=None,
        claimed_amount=Decimal("40000.00"),
        is_accident=True,
    )
    assert acc_ok["eligible"] is True
    assert acc_ok["recommended_payable"] == Decimal("40000.00")
    assert acc_ok["breakdown"]["is_accident"] is True
    assert acc_ok["breakdown"]["initial_waiting_waived_for_accident"] is True

    # Accident + PED -> STILL blocked by PED waiting period
    acc_ped = evaluate_claim_rules(
        pol,
        member,
        diagnosis="Road accident with cardiac complication",
        procedure_category=None,
        is_ped_related=True,
        is_specific_disease=False,
        admission_date=date(2026, 1, 5),
        discharge_date=date(2026, 1, 7),
        room_rent_per_day=None,
        claimed_amount=Decimal("40000.00"),
        is_accident=True,
    )
    assert acc_ped["eligible"] is False
    assert any("PED" in r for r in acc_ped["blocking_reasons"])

    # Accident + specific disease -> STILL blocked by specific disease waiting period
    acc_spec = evaluate_claim_rules(
        pol,
        member,
        diagnosis="Accident revealing cataract",
        procedure_category="cataract",
        is_ped_related=False,
        is_specific_disease=True,
        admission_date=date(2026, 1, 5),
        discharge_date=date(2026, 1, 7),
        room_rent_per_day=None,
        claimed_amount=Decimal("40000.00"),
        is_accident=True,
    )
    assert acc_spec["eligible"] is False
    assert any("Specific disease" in r for r in acc_spec["blocking_reasons"])


# ─── Fix 4: Whole-word, case-insensitive exclusions ───────────────────────────
def test_exclusions_whole_word_case_insensitive():
    pol, member = _make_claim_policy_and_member(
        exclusions=["war", "flu"],
        room_rent_cap_percent=Decimal("0"),
        icu_cap_percent=Decimal("0"),
    )

    # Short exclusions "war" and "flu" must NOT match inside "ward" or "reflux"
    no_false_match = evaluate_claim_rules(
        pol,
        member,
        diagnosis="General ward observation for acid reflux",
        procedure_category="gastroenterology",
        is_ped_related=False,
        is_specific_disease=False,
        admission_date=date(2026, 4, 1),
        discharge_date=date(2026, 4, 2),
        room_rent_per_day=None,
        claimed_amount=Decimal("15000.00"),
    )
    assert no_false_match["eligible"] is True
    assert no_false_match["blocking_reasons"] == []

    # Exact whole word (different case) MUST match and block
    exact_match = evaluate_claim_rules(
        pol,
        member,
        diagnosis="WAR injury during deployment",
        procedure_category=None,
        is_ped_related=False,
        is_specific_disease=False,
        admission_date=date(2026, 4, 1),
        discharge_date=date(2026, 4, 2),
        room_rent_per_day=None,
        claimed_amount=Decimal("15000.00"),
    )
    assert exact_match["eligible"] is False
    assert any("war" in r.lower() for r in exact_match["blocking_reasons"])
