"""Deterministic Health Insurance premium calculator & plan matcher (no AI, Decimal ROUND_HALF_UP)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.insurance import InsMember, InsPlan, InsPlanRider, InsPremiumRate

TWO_PLACES = Decimal("0.01")
HUNDRED = Decimal("100")


def q2(value: Decimal | int | str) -> Decimal:
    return Decimal(str(value)).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def compute_age(dob: date, as_of: date) -> int:
    return as_of.year - dob.year - ((as_of.month, as_of.day) < (dob.month, dob.day))


@dataclass(frozen=True)
class MemberInput:
    id: UUID
    full_name: str
    relation: str
    dob: date


@dataclass(frozen=True)
class RateInput:
    age_min: int
    age_max: int
    city_tier: int
    sum_insured: Decimal
    tenure_years: int
    base_premium: Decimal
    is_active: bool = True


@dataclass(frozen=True)
class RiderInput:
    id: UUID
    name: str
    premium_type: str
    premium_value: Decimal
    min_age: int | None = None
    max_age: int | None = None
    is_mandatory: bool = False
    is_active: bool = True


@dataclass(frozen=True)
class PlanInput:
    id: UUID
    name: str
    plan_code: str
    plan_type: str
    status: str
    is_active: bool
    min_entry_age: int
    max_entry_age: int
    sum_insured_options: list
    tenure_options: list
    floater_discount_percent: Decimal
    gst_percent: Decimal


def calculate_plan_quote(
    *,
    plan: PlanInput,
    rates: Iterable[RateInput],
    riders: Iterable[RiderInput],
    members: list[MemberInput],
    city_tier: int,
    sum_insured: Decimal,
    tenure_years: int,
    selected_rider_ids: set[UUID] | None = None,
    as_of: date | None = None,
) -> dict:
    """Pure deterministic premium calculation returning Decimal totals and an immutable breakdown_json."""
    eval_date = as_of or date.today()
    si_target = q2(sum_insured)

    if plan.status != "active" or not plan.is_active:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Plan '{plan.plan_code}' is not active.",
        )

    if not members:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one insured member is required for premium calculation.",
        )

    allowed_si = [q2(v) for v in (plan.sum_insured_options or [])]
    if allowed_si and si_target not in allowed_si:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Sum insured {si_target} is not available on plan '{plan.plan_code}'.",
        )

    allowed_tenures = [int(t) for t in (plan.tenure_options or [])]
    if allowed_tenures and tenure_years not in allowed_tenures:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Tenure {tenure_years} year(s) is not available on plan '{plan.plan_code}'.",
        )

    active_rates = [r for r in rates if r.is_active]
    member_rows: list[dict] = []
    member_ages: list[tuple[MemberInput, int]] = []
    base_sum = Decimal("0.00")

    for m in members:
        age = compute_age(m.dob, eval_date)
        if age < plan.min_entry_age or age > plan.max_entry_age:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"Member '{m.full_name}' (age {age}) is outside entry age "
                    f"{plan.min_entry_age}-{plan.max_entry_age} for plan '{plan.plan_code}'."
                ),
            )

        matched_rate = next(
            (
                r
                for r in active_rates
                if r.city_tier == city_tier
                and q2(r.sum_insured) == si_target
                and r.tenure_years == tenure_years
                and r.age_min <= age <= r.age_max
            ),
            None,
        )
        if matched_rate is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"No active premium rate found for member '{m.full_name}' "
                    f"(age {age}, tier {city_tier}, sum insured {si_target}, tenure {tenure_years}y)."
                ),
            )

        m_prem = q2(matched_rate.base_premium)
        base_sum += m_prem
        member_ages.append((m, age))
        member_rows.append(
            {
                "member_id": str(m.id),
                "full_name": m.full_name,
                "relation": m.relation,
                "age": age,
                "base_premium": str(m_prem),
            }
        )

    estimated_base_premium = q2(base_sum)
    if estimated_base_premium <= Decimal("0.00"):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Calculated base premium must be greater than zero.",
        )

    floater_pct = Decimal(str(plan.floater_discount_percent or 0))
    if plan.plan_type == "family_floater" and floater_pct > Decimal("0"):
        floater_discount = q2(estimated_base_premium * (floater_pct / HUNDRED))
    else:
        floater_pct = Decimal("0.00")
        floater_discount = Decimal("0.00")

    discounted_base = q2(estimated_base_premium - floater_discount)

    # Rider age check uses proposer ('self'), or eldest member if no 'self'
    self_pair = next(((m, age) for m, age in member_ages if m.relation == "self"), None)
    ref_member, ref_age = self_pair if self_pair is not None else max(member_ages, key=lambda pair: pair[1])

    selected_ids = selected_rider_ids or set()
    applied_riders: list[dict] = []
    skipped_riders: list[dict] = []
    riders_sum = Decimal("0.00")

    for rider in riders:
        if not rider.is_active:
            continue
        if not rider.is_mandatory and rider.id not in selected_ids:
            continue

        out_of_min = rider.min_age is not None and ref_age < rider.min_age
        out_of_max = rider.max_age is not None and ref_age > rider.max_age
        if out_of_min or out_of_max:
            reason = (
                f"Proposer/reference member '{ref_member.full_name}' (age {ref_age}) "
                f"is outside rider age range ({rider.min_age}-{rider.max_age})."
            )
            if rider.is_mandatory:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Mandatory rider '{rider.name}' cannot be applied: {reason}",
                )
            skipped_riders.append(
                {
                    "rider_id": str(rider.id),
                    "name": rider.name,
                    "reason": reason,
                }
            )
            continue

        val = Decimal(str(rider.premium_value))
        if rider.premium_type == "percent":
            rider_amt = q2(discounted_base * (val / HUNDRED))
        else:
            rider_amt = q2(val)

        riders_sum += rider_amt
        applied_riders.append(
            {
                "rider_id": str(rider.id),
                "name": rider.name,
                "premium_type": rider.premium_type,
                "premium_value": str(q2(val)),
                "is_mandatory": rider.is_mandatory,
                "amount": str(rider_amt),
            }
        )

    riders_total = q2(riders_sum)
    taxable_total = q2(discounted_base + riders_total)
    gst_pct = Decimal(str(plan.gst_percent or 0))
    gst_amount = q2(taxable_total * (gst_pct / HUNDRED))
    total_payable = q2(taxable_total + gst_amount)

    breakdown_json = {
        "as_of": eval_date.isoformat(),
        "plan_id": str(plan.id),
        "plan_code": plan.plan_code,
        "plan_name": plan.name,
        "plan_type": plan.plan_type,
        "city_tier": city_tier,
        "sum_insured": str(si_target),
        "tenure_years": tenure_years,
        "members": member_rows,
        "estimated_base_premium": str(estimated_base_premium),
        "floater_discount_percent": str(q2(floater_pct)),
        "floater_discount": str(floater_discount),
        "discounted_base": str(discounted_base),
        "riders": applied_riders,
        "skipped_riders": skipped_riders,
        "riders_total": str(riders_total),
        "gst_percent": str(q2(gst_pct)),
        "gst_amount": str(gst_amount),
        "total_payable": str(total_payable),
    }

    return {
        "estimated_base_premium": estimated_base_premium,
        "floater_discount": floater_discount,
        "riders_total": riders_total,
        "gst_amount": gst_amount,
        "total_payable": total_payable,
        "breakdown_json": breakdown_json,
    }


def _to_plan_input(plan: InsPlan) -> PlanInput:
    return PlanInput(
        id=plan.id,
        name=plan.name,
        plan_code=plan.plan_code,
        plan_type=plan.plan_type,
        status=plan.status,
        is_active=plan.is_active,
        min_entry_age=plan.min_entry_age,
        max_entry_age=plan.max_entry_age,
        sum_insured_options=list(plan.sum_insured_options or []),
        tenure_options=list(plan.tenure_options or []),
        floater_discount_percent=Decimal(str(plan.floater_discount_percent or 0)),
        gst_percent=Decimal(str(plan.gst_percent or 0)),
    )


def price_plan_from_db(
    db: Session,
    *,
    tenant_id: UUID,
    plan_id: UUID,
    member_ids: list[UUID],
    city_tier: int,
    sum_insured: Decimal,
    tenure_years: int,
    selected_rider_ids: set[UUID] | None = None,
    as_of: date | None = None,
) -> dict:
    """Thin DB wrapper loading plan, active rates, active riders, and members (no commits)."""
    plan = db.query(InsPlan).filter(InsPlan.id == plan_id, InsPlan.tenant_id == tenant_id).first()
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance plan not found.")

    if not member_ids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="At least one insured member is required.",
        )

    members_db = (
        db.query(InsMember)
        .filter(InsMember.tenant_id == tenant_id, InsMember.id.in_(member_ids))
        .all()
    )
    by_id = {m.id: m for m in members_db}
    ordered_members: list[MemberInput] = []
    for mid in member_ids:
        m = by_id.get(mid)
        if not m:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Insured member {mid} not found.")
        ordered_members.append(MemberInput(id=m.id, full_name=m.full_name, relation=m.relation, dob=m.dob))

    rates_db = (
        db.query(InsPremiumRate)
        .filter(
            InsPremiumRate.tenant_id == tenant_id,
            InsPremiumRate.plan_id == plan.id,
            InsPremiumRate.is_active.is_(True),
        )
        .all()
    )
    riders_db = (
        db.query(InsPlanRider)
        .filter(
            InsPlanRider.tenant_id == tenant_id,
            InsPlanRider.plan_id == plan.id,
            InsPlanRider.is_active.is_(True),
        )
        .all()
    )

    return calculate_plan_quote(
        plan=_to_plan_input(plan),
        rates=[
            RateInput(
                age_min=r.age_min,
                age_max=r.age_max,
                city_tier=r.city_tier,
                sum_insured=Decimal(str(r.sum_insured)),
                tenure_years=r.tenure_years,
                base_premium=Decimal(str(r.base_premium)),
                is_active=r.is_active,
            )
            for r in rates_db
        ],
        riders=[
            RiderInput(
                id=rd.id,
                name=rd.name,
                premium_type=rd.premium_type,
                premium_value=Decimal(str(rd.premium_value)),
                min_age=rd.min_age,
                max_age=rd.max_age,
                is_mandatory=rd.is_mandatory,
                is_active=rd.is_active,
            )
            for rd in riders_db
        ],
        members=ordered_members,
        city_tier=city_tier,
        sum_insured=sum_insured,
        tenure_years=tenure_years,
        selected_rider_ids=selected_rider_ids,
        as_of=as_of,
    )


def match_active_plans_from_db(
    db: Session,
    *,
    tenant_id: UUID,
    plan_type: str,
    member_ids: list[UUID],
    city_tier: int,
    sum_insured: Decimal,
    tenure_years: int,
    budget_max: Decimal | None = None,
    selected_rider_ids: set[UUID] | None = None,
    as_of: date | None = None,
) -> list[dict]:
    """Deterministically match active plans that have valid active rates for all members."""
    plans = (
        db.query(InsPlan)
        .filter(
            InsPlan.tenant_id == tenant_id,
            InsPlan.plan_type == plan_type,
            InsPlan.status == "active",
            InsPlan.is_active.is_(True),
        )
        .all()
    )
    matches: list[dict] = []
    for plan in plans:
        try:
            quote = price_plan_from_db(
                db,
                tenant_id=tenant_id,
                plan_id=plan.id,
                member_ids=member_ids,
                city_tier=city_tier,
                sum_insured=sum_insured,
                tenure_years=tenure_years,
                selected_rider_ids=selected_rider_ids,
                as_of=as_of,
            )
        except HTTPException:
            continue

        if budget_max is not None and quote["total_payable"] > q2(budget_max):
            continue

        matches.append(
            {
                "plan_id": plan.id,
                "plan_code": plan.plan_code,
                "plan_name": plan.name,
                "plan_type": plan.plan_type,
                **quote,
            }
        )

    matches.sort(key=lambda item: item["total_payable"])
    return matches
