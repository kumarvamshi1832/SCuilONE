"""Deterministic Term Life quote & rating engine (Decimal ROUND_HALF_UP, no AI)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.term_life import TlPlan, TlPlanRate, TlPlanRider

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


def calculate_term_life_quote(
    *,
    plan: TlPlan,
    rates: list[TlPlanRate],
    riders: list[TlPlanRider],
    age: int,
    gender: str,
    is_smoker: bool,
    term_years: int,
    sum_assured: Decimal,
    selected_rider_ids: list[UUID] | None = None,
) -> dict:
    """Pure deterministic Term Life quote calculation."""
    if not plan.is_active or plan.status != "active":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Term life plan '{plan.plan_code}' is not active.",
        )
    if age < plan.min_entry_age or age > plan.max_entry_age:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Applicant age {age} is outside plan entry age ({plan.min_entry_age}-{plan.max_entry_age}).",
        )
    if term_years < plan.term_min_years or term_years > plan.term_max_years:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Policy term {term_years}y is outside plan range ({plan.term_min_years}-{plan.term_max_years}y).",
        )

    sa_q = _q2(Decimal(str(sum_assured)))
    if plan.sum_assured_options:
        allowed_sas = {_q2(Decimal(str(x))) for x in plan.sum_assured_options}
        if sa_q not in allowed_sas:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"Sum assured {sa_q} is not in plan sum_assured_options.",
            )

    matched_rate = None
    for r in rates:
        if r.deleted_at is not None or not r.is_active:
            continue
        if (
            r.gender == gender
            and bool(r.is_smoker) == bool(is_smoker)
            and r.term_years == term_years
            and _q2(Decimal(str(r.sum_assured))) == sa_q
            and r.age_min <= age <= r.age_max
        ):
            matched_rate = r
            break

    if matched_rate is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"No active term life rate for age={age}, gender={gender}, "
                f"smoker={is_smoker}, term={term_years}, sum_assured={sa_q}."
            ),
        )

    base_annual = _q2(Decimal(str(matched_rate.annual_premium)))

    active_riders_by_id = {
        str(rd.id): rd for rd in riders if rd.deleted_at is None and rd.is_active
    }
    requested_ids = {str(rid) for rid in (selected_rider_ids or [])}
    unknown = requested_ids - set(active_riders_by_id.keys())
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="One or more selected riders are invalid or inactive for this plan.",
        )

    included_riders: list[dict] = []
    riders_total = Decimal("0.00")
    for rd in sorted(active_riders_by_id.values(), key=lambda x: x.rider_code):
        if not rd.is_mandatory and str(rd.id) not in requested_ids:
            continue
        if rd.premium_type == "fixed":
            r_prem = _q2(Decimal(str(rd.premium_value)))
        else:
            r_prem = _q2(base_annual * Decimal(str(rd.premium_value)) / Decimal("100.00"))

        if rd.payout_type == "fixed":
            r_payout = _q2(Decimal(str(rd.payout_value)))
        else:
            r_payout = _q2(sa_q * Decimal(str(rd.payout_value)) / Decimal("100.00"))

        riders_total = _q2(riders_total + r_prem)
        included_riders.append(
            {
                "rider_id": str(rd.id),
                "rider_code": rd.rider_code,
                "name": rd.name,
                "is_mandatory": bool(rd.is_mandatory),
                "payout_type": rd.payout_type,
                "payout_amount": str(r_payout),
                "premium_type": rd.premium_type,
                "premium_amount": str(r_prem),
            }
        )

    subtotal = _q2(base_annual + riders_total)
    gst_pct = _q2(Decimal(str(plan.gst_percent or 0)))
    gst_amount = _q2(subtotal * gst_pct / Decimal("100.00"))
    total_payable = _q2(subtotal + gst_amount)

    return {
        "plan_id": plan.id,
        "plan_code": plan.plan_code,
        "plan_name": plan.name,
        "age": age,
        "gender": gender,
        "is_smoker": bool(is_smoker),
        "term_years": term_years,
        "sum_assured": sa_q,
        "base_annual_premium": base_annual,
        "riders_total": riders_total,
        "gst_percent": gst_pct,
        "gst_amount": gst_amount,
        "total_payable": total_payable,
        "selected_riders": included_riders,
    }


def price_term_life_plan_from_db(
    db: Session,
    *,
    tenant_id: UUID,
    plan_id: UUID,
    age: int,
    gender: str,
    is_smoker: bool,
    term_years: int,
    sum_assured: Decimal,
    selected_rider_ids: list[UUID] | None = None,
) -> dict:
    plan = (
        db.query(TlPlan)
        .filter(TlPlan.id == plan_id, TlPlan.tenant_id == tenant_id, TlPlan.deleted_at.is_(None))
        .first()
    )
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life plan not found.")

    rates = (
        db.query(TlPlanRate)
        .filter(
            TlPlanRate.plan_id == plan.id,
            TlPlanRate.tenant_id == tenant_id,
            TlPlanRate.deleted_at.is_(None),
        )
        .all()
    )
    riders = (
        db.query(TlPlanRider)
        .filter(
            TlPlanRider.plan_id == plan.id,
            TlPlanRider.tenant_id == tenant_id,
            TlPlanRider.deleted_at.is_(None),
        )
        .all()
    )
    return calculate_term_life_quote(
        plan=plan,
        rates=rates,
        riders=riders,
        age=age,
        gender=gender,
        is_smoker=is_smoker,
        term_years=term_years,
        sum_assured=sum_assured,
        selected_rider_ids=selected_rider_ids,
    )
