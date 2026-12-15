"""Unit tests for deterministic Health Insurance premium calculator (Checkpoint 2.2)."""
from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.models.insurance import InsCustomer, InsMember, InsPlan, InsPremiumRate
from app.models.tenant import Tenant
from app.services.insurance_quote_service import (
    MemberInput,
    PlanInput,
    RateInput,
    RiderInput,
    calculate_plan_quote,
    match_active_plans_from_db,
    q2,
)

AS_OF = date(2026, 12, 15)


def _sample_floater_plan(*, status: str = "active", is_active: bool = True) -> PlanInput:
    return PlanInput(
        id=uuid.uuid4(),
        name="SecureCare Family Gold",
        plan_code="SC-FAM-G",
        plan_type="family_floater",
        status=status,
        is_active=is_active,
        min_entry_age=0,
        max_entry_age=65,
        sum_insured_options=[500000, 1000000],
        tenure_options=[1, 2],
        floater_discount_percent=Decimal("10.00"),
        gst_percent=Decimal("18.00"),
    )


def _sample_rates() -> list[RateInput]:
    return [
        RateInput(age_min=0, age_max=17, city_tier=1, sum_insured=Decimal("500000"), tenure_years=1, base_premium=Decimal("4000.00")),
        RateInput(age_min=18, age_max=35, city_tier=1, sum_insured=Decimal("500000"), tenure_years=1, base_premium=Decimal("8200.00")),
        RateInput(age_min=36, age_max=45, city_tier=1, sum_insured=Decimal("500000"), tenure_years=1, base_premium=Decimal("9800.00")),
        RateInput(age_min=46, age_max=65, city_tier=1, sum_insured=Decimal("500000"), tenure_years=1, base_premium=Decimal("19500.00")),
    ]


def test_fixed_floater_example_exact_numbers():
    plan = _sample_floater_plan()
    maternity_id = uuid.uuid4()
    riders = [
        RiderInput(
            id=maternity_id,
            name="Maternity Cover",
            premium_type="flat",
            premium_value=Decimal("4000.00"),
            min_age=18,
            max_age=45,
            is_mandatory=False,
        )
    ]
    members = [
        MemberInput(id=uuid.uuid4(), full_name="Raj", relation="self", dob=date(1985, 1, 1)),      # age 41 -> 9800
        MemberInput(id=uuid.uuid4(), full_name="Priya", relation="spouse", dob=date(1994, 1, 1)),  # age 32 -> 8200
        MemberInput(id=uuid.uuid4(), full_name="Aarav", relation="son", dob=date(2016, 1, 1)),     # age 10 -> 4000
        MemberInput(id=uuid.uuid4(), full_name="Suresh", relation="father", dob=date(1966, 1, 1)), # age 60 -> 19500
    ]

    result = calculate_plan_quote(
        plan=plan,
        rates=_sample_rates(),
        riders=riders,
        members=members,
        city_tier=1,
        sum_insured=Decimal("500000"),
        tenure_years=1,
        selected_rider_ids={maternity_id},
        as_of=AS_OF,
    )

    assert result["estimated_base_premium"] == Decimal("41500.00")
    assert result["floater_discount"] == Decimal("4150.00")
    assert result["breakdown_json"]["discounted_base"] == "37350.00"
    assert result["riders_total"] == Decimal("4000.00")
    assert result["gst_amount"] == Decimal("7443.00")
    assert result["total_payable"] == Decimal("48793.00")


def test_individual_plan_no_floater_discount_and_percent_and_mandatory_riders():
    plan = PlanInput(
        id=uuid.uuid4(),
        name="Individual Care",
        plan_code="SC-IND-1",
        plan_type="individual",
        status="active",
        is_active=True,
        min_entry_age=18,
        max_entry_age=65,
        sum_insured_options=[500000],
        tenure_options=[1],
        floater_discount_percent=Decimal("10.00"),  # ignored for individual
        gst_percent=Decimal("18.00"),
    )
    mand_id = uuid.uuid4()
    opt_pct_id = uuid.uuid4()
    out_of_age_opt_id = uuid.uuid4()
    riders = [
        RiderInput(id=mand_id, name="Consumables", premium_type="flat", premium_value=Decimal("500.00"), is_mandatory=True),
        RiderInput(id=opt_pct_id, name="Critical Illness", premium_type="percent", premium_value=Decimal("10.00"), min_age=18, max_age=50),
        RiderInput(id=out_of_age_opt_id, name="Young Adult Rider", premium_type="flat", premium_value=Decimal("300.00"), min_age=18, max_age=25),
    ]
    members = [MemberInput(id=uuid.uuid4(), full_name="Anita", relation="self", dob=date(1990, 5, 1))]  # age 36 -> 9800

    res = calculate_plan_quote(
        plan=plan,
        rates=_sample_rates(),
        riders=riders,
        members=members,
        city_tier=1,
        sum_insured=Decimal("500000"),
        tenure_years=1,
        selected_rider_ids={opt_pct_id, out_of_age_opt_id},
        as_of=AS_OF,
    )

    assert res["estimated_base_premium"] == Decimal("9800.00")
    assert res["floater_discount"] == Decimal("0.00")
    # Mandatory 500 + 10% of 9800 (980) = 1480; Young Adult Rider skipped
    assert res["riders_total"] == Decimal("1480.00")
    assert len(res["breakdown_json"]["skipped_riders"]) == 1
    assert res["breakdown_json"]["skipped_riders"][0]["name"] == "Young Adult Rider"
    # Taxable = 9800 + 1480 = 11280; GST 18% = 2030.40; Total = 13310.40
    assert res["gst_amount"] == Decimal("2030.40")
    assert res["total_payable"] == Decimal("13310.40")


def test_out_of_range_mandatory_rider_raises_422():
    plan = _sample_floater_plan()
    riders = [
        RiderInput(id=uuid.uuid4(), name="Mand Age Capped", premium_type="flat", premium_value=Decimal("200"), min_age=18, max_age=30, is_mandatory=True)
    ]
    members = [MemberInput(id=uuid.uuid4(), full_name="Elder", relation="father", dob=date(1970, 1, 1))]  # no self -> eldest age 56

    with pytest.raises(HTTPException) as exc:
        calculate_plan_quote(
            plan=plan,
            rates=_sample_rates(),
            riders=riders,
            members=members,
            city_tier=1,
            sum_insured=Decimal("500000"),
            tenure_years=1,
            as_of=AS_OF,
        )
    assert exc.value.status_code == 422
    assert "Mand Age Capped" in exc.value.detail


def test_no_matching_rate_and_outside_entry_age_422_naming_member():
    plan = PlanInput(
        id=uuid.uuid4(),
        name="Adult Only",
        plan_code="SC-ADULT",
        plan_type="individual",
        status="active",
        is_active=True,
        min_entry_age=18,
        max_entry_age=60,
        sum_insured_options=[500000],
        tenure_options=[1],
        floater_discount_percent=Decimal("0.00"),
        gst_percent=Decimal("18.00"),
    )

    # Outside entry age (age 64 > 60)
    with pytest.raises(HTTPException) as exc_age:
        calculate_plan_quote(
            plan=plan,
            rates=_sample_rates(),
            riders=[],
            members=[MemberInput(id=uuid.uuid4(), full_name="Ramesh", relation="self", dob=date(1962, 1, 1))],
            city_tier=1,
            sum_insured=Decimal("500000"),
            tenure_years=1,
            as_of=AS_OF,
        )
    assert exc_age.value.status_code == 422
    assert "Ramesh" in exc_age.value.detail

    # No matching rate (city_tier=2 has no rates)
    with pytest.raises(HTTPException) as exc_rate:
        calculate_plan_quote(
            plan=plan,
            rates=_sample_rates(),
            riders=[],
            members=[MemberInput(id=uuid.uuid4(), full_name="Kavya", relation="self", dob=date(1992, 1, 1))],
            city_tier=2,
            sum_insured=Decimal("500000"),
            tenure_years=1,
            as_of=AS_OF,
        )
    assert exc_rate.value.status_code == 422
    assert "Kavya" in exc_rate.value.detail


def test_rounding_half_up_at_005():
    assert q2(Decimal("10.005")) == Decimal("10.01")
    assert q2(Decimal("10.015")) == Decimal("10.02")

    # 100.05 * 10% = 10.005 -> rounds HALF_UP to 10.01
    plan = _sample_floater_plan()
    rates = [RateInput(age_min=18, age_max=45, city_tier=1, sum_insured=Decimal("500000"), tenure_years=1, base_premium=Decimal("100.05"))]
    res = calculate_plan_quote(
        plan=plan,
        rates=rates,
        riders=[],
        members=[MemberInput(id=uuid.uuid4(), full_name="Test", relation="self", dob=date(1990, 1, 1))],
        city_tier=1,
        sum_insured=Decimal("500000"),
        tenure_years=1,
        as_of=AS_OF,
    )
    assert res["floater_discount"] == Decimal("10.01")


def test_inactive_plan_and_inactive_rate_not_matched(db_session):
    tenant = Tenant(
        id=uuid.uuid4(),
        name="Match Test Insurer",
        industry="insurance_agencies",
        business_type=None,
        status="Active",
    )
    db_session.add(tenant)
    db_session.flush()

    cust = InsCustomer(id=uuid.uuid4(), tenant_id=tenant.id, full_name="Buyer", phone="9000000001")
    db_session.add(cust)
    db_session.flush()
    mem = InsMember(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        customer_id=cust.id,
        full_name="Buyer Self",
        relation="self",
        dob=date(1990, 1, 1),
    )
    db_session.add(mem)

    p_inactive = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="Inactive Plan",
        plan_code="INACT-1",
        plan_type="individual",
        status="active",
        is_active=False,
        sum_insured_options=[500000],
        tenure_options=[1],
    )
    p_rate_inactive = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="Rate Inactive Plan",
        plan_code="R-INACT",
        plan_type="individual",
        status="active",
        is_active=True,
        sum_insured_options=[500000],
        tenure_options=[1],
    )
    p_good = InsPlan(
        id=uuid.uuid4(),
        tenant_id=tenant.id,
        name="Good Plan",
        plan_code="GOOD-1",
        plan_type="individual",
        status="active",
        is_active=True,
        sum_insured_options=[500000],
        tenure_options=[1],
    )
    db_session.add_all([p_inactive, p_rate_inactive, p_good])
    db_session.flush()

    db_session.add_all(
        [
            InsPremiumRate(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                plan_id=p_inactive.id,
                age_min=18,
                age_max=45,
                city_tier=1,
                sum_insured=500000,
                tenure_years=1,
                base_premium=5000,
                is_active=True,
            ),
            InsPremiumRate(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                plan_id=p_rate_inactive.id,
                age_min=18,
                age_max=45,
                city_tier=1,
                sum_insured=500000,
                tenure_years=1,
                base_premium=6000,
                is_active=False,
            ),
            InsPremiumRate(
                id=uuid.uuid4(),
                tenant_id=tenant.id,
                plan_id=p_good.id,
                age_min=18,
                age_max=45,
                city_tier=1,
                sum_insured=500000,
                tenure_years=1,
                base_premium=9000,
                is_active=True,
            ),
        ]
    )
    db_session.flush()

    matches = match_active_plans_from_db(
        db_session,
        tenant_id=tenant.id,
        plan_type="individual",
        member_ids=[mem.id],
        city_tier=1,
        sum_insured=Decimal("500000"),
        tenure_years=1,
        as_of=AS_OF,
    )
    assert len(matches) == 1
    assert matches[0]["plan_id"] == p_good.id
