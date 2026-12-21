"""Deterministic Personal Accident (PA) quote & rating engine (Decimal ROUND_HALF_UP, no AI)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.personal_accident import PaPlan, PaPlanRate

TWO_DP = Decimal("0.01")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def compute_age(dob: date, as_of: date | None = None) -> int:
    ref = as_of or date.today()
    years = ref.year - dob.year - ((ref.month, ref.day) < (dob.month, dob.day))
    if years < 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Date of birth cannot be in the future.",
        )
    return years


def calculate_pa_quote(
    *,
    plan: PaPlan,
    rates: list[PaPlanRate],
    age: int,
    occupation_class: str,
    sum_insured: Decimal,
) -> dict:
    """Pure deterministic PA quote calculation."""
    if not plan.is_active or plan.status != "active":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"PA plan '{plan.plan_code}' is not active.",
        )
    if age < plan.min_entry_age or age > plan.max_entry_age:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Applicant age {age} is outside plan entry age ({plan.min_entry_age}-{plan.max_entry_age}).",
        )

    si_q = _q2(Decimal(str(sum_insured)))
    if plan.sum_insured_options:
        allowed_sis = {_q2(Decimal(str(x))) for x in plan.sum_insured_options}
        if si_q not in allowed_sis:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Sum insured {si_q} is not in plan sum_insured_options.",
            )

    matched_rate = None
    for r in rates:
        if r.deleted_at is not None or not r.is_active:
            continue
        if (
            r.occupation_class == occupation_class
            and _q2(Decimal(str(r.sum_insured))) == si_q
            and r.age_min <= age <= r.age_max
        ):
            matched_rate = r
            break

    if matched_rate is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"No active PA rate for age={age}, occupation_class={occupation_class}, sum_insured={si_q}.",
        )

    base_annual = _q2(Decimal(str(matched_rate.annual_premium)))
    gst_pct = _q2(Decimal(str(plan.gst_percent or 0)))
    gst_amount = _q2(base_annual * gst_pct / Decimal("100.00"))
    total_payable = _q2(base_annual + gst_amount)

    return {
        "plan_id": plan.id,
        "plan_code": plan.plan_code,
        "plan_name": plan.name,
        "age": age,
        "occupation_class": occupation_class,
        "sum_insured": si_q,
        "base_annual_premium": base_annual,
        "gst_percent": gst_pct,
        "gst_amount": gst_amount,
        "total_payable": total_payable,
    }


def price_pa_plan_from_db(
    db: Session,
    *,
    tenant_id: UUID,
    plan_id: UUID,
    age: int,
    occupation_class: str,
    sum_insured: Decimal,
) -> dict:
    plan = (
        db.query(PaPlan)
        .filter(PaPlan.id == plan_id, PaPlan.tenant_id == tenant_id, PaPlan.deleted_at.is_(None))
        .first()
    )
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA plan not found.")

    rates = (
        db.query(PaPlanRate)
        .filter(PaPlanRate.plan_id == plan.id, PaPlanRate.tenant_id == tenant_id, PaPlanRate.deleted_at.is_(None))
        .all()
    )
    return calculate_pa_quote(
        plan=plan,
        rates=rates,
        age=age,
        occupation_class=occupation_class,
        sum_insured=sum_insured,
    )
