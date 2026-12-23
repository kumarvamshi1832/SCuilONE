"""Pure deterministic Travel Insurance quote engine (Decimal ROUND_HALF_UP, no AI)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.travel import TrvPlan, TrvPlanAddon, TrvPlanRate

TWO_DP = Decimal("0.01")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def mask_passport(raw: str | None) -> str | None:
    """Return masked passport number (last 4 characters only)."""
    if not raw or not raw.strip():
        return None
    s = raw.strip()
    if len(s) <= 4:
        return "****" + s
    return "*" * (len(s) - 4) + s[-4:]


def calculate_travel_quote(
    *,
    plan: TrvPlan,
    rates: list[TrvPlanRate],
    addons: list[TrvPlanAddon],
    trip_type: str,
    region: str,
    trip_start_date: date,
    trip_end_date: date,
    traveler_ages: list[int],
    selected_addon_ids: list[UUID] | None = None,
    as_of: date | None = None,
) -> dict:
    """Pure deterministic travel premium calculation."""
    if not plan.is_active or plan.status != "active":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Travel plan '{plan.plan_code}' is not active.",
        )
    if plan.trip_type != trip_type:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Plan '{plan.plan_code}' is for '{plan.trip_type}', not '{trip_type}'.",
        )
    if plan.region != region:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Plan '{plan.plan_code}' covers region '{plan.region}', not '{region}'.",
        )
    if region == "schengen" and not plan.schengen_compliant:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Plan '{plan.plan_code}' is not Schengen-compliant.",
        )
    if trip_end_date < trip_start_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="trip_end_date cannot be before trip_start_date.",
        )
    if not traveler_ages:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="At least one traveler age is required.",
        )

    trip_days = (trip_end_date - trip_start_date).days + 1
    if trip_days > plan.max_trip_days:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Trip duration ({trip_days} days) exceeds plan max_trip_days ({plan.max_trip_days}).",
        )

    ref_date = as_of or date.today()
    base_total = Decimal("0.00")
    breakdown: list[dict] = []

    for idx, age in enumerate(traveler_ages):
        matched_rate = None
        for r in rates:
            if r.deleted_at is not None or not r.is_active:
                continue
            if r.region != region:
                continue
            if r.effective_from > ref_date:
                continue
            if r.effective_to is not None and r.effective_to < ref_date:
                continue
            if r.min_age <= age <= r.max_age and r.min_days <= trip_days <= r.max_days:
                matched_rate = r
                break
        if matched_rate is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"No active travel rate for traveler #{idx + 1} (age={age}, days={trip_days}, region={region}).",
            )
        rate_amt = _q2(Decimal(str(matched_rate.rate_amount)))
        if matched_rate.pricing_type == "per_day":
            t_prem = _q2(rate_amt * Decimal(str(trip_days)))
        else:
            t_prem = rate_amt
        base_total = _q2(base_total + t_prem)
        breakdown.append(
            {
                "traveler_index": idx + 1,
                "age": age,
                "pricing_type": matched_rate.pricing_type,
                "rate_amount": str(rate_amt),
                "trip_days": trip_days,
                "premium": str(t_prem),
            }
        )

    active_addons = {
        str(a.id): a for a in addons if a.deleted_at is None and a.is_active
    }
    requested_ids = {str(aid) for aid in (selected_addon_ids or [])}
    unknown = requested_ids - set(active_addons.keys())
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="One or more selected add-ons are invalid or inactive for this plan.",
        )

    included_addons: list[dict] = []
    addons_total = Decimal("0.00")
    for ad in sorted(active_addons.values(), key=lambda x: x.addon_code):
        if not ad.is_mandatory and str(ad.id) not in requested_ids:
            continue
        if ad.pricing_type == "fixed":
            price = _q2(Decimal(str(ad.amount)))
        else:
            price = _q2(base_total * Decimal(str(ad.amount)) / Decimal("100.00"))
        addons_total = _q2(addons_total + price)
        included_addons.append(
            {
                "addon_id": str(ad.id),
                "addon_code": ad.addon_code,
                "name": ad.name,
                "is_mandatory": bool(ad.is_mandatory),
                "pricing_type": ad.pricing_type,
                "amount": str(price),
            }
        )

    taxable = _q2(base_total + addons_total)
    gst_pct = _q2(Decimal(str(plan.gst_percent or 0)))
    gst_amount = _q2(taxable * gst_pct / Decimal("100.00"))
    total_payable = _q2(taxable + gst_amount)

    return {
        "plan_id": plan.id,
        "plan_code": plan.plan_code,
        "plan_name": plan.name,
        "trip_type": trip_type,
        "region": region,
        "currency": plan.currency,
        "trip_start_date": trip_start_date,
        "trip_end_date": trip_end_date,
        "trip_days": trip_days,
        "traveler_ages": list(traveler_ages),
        "base_premium": base_total,
        "addons_total": addons_total,
        "taxable_amount": taxable,
        "gst_percent": gst_pct,
        "gst_amount": gst_amount,
        "total_payable": total_payable,
        "selected_addons": included_addons,
        "traveler_breakdown": breakdown,
    }


def price_travel_plan_from_db(
    db: Session,
    *,
    tenant_id: UUID,
    plan_id: UUID,
    trip_type: str,
    region: str,
    trip_start_date: date,
    trip_end_date: date,
    traveler_ages: list[int],
    selected_addon_ids: list[UUID] | None = None,
    as_of: date | None = None,
) -> dict:
    plan = (
        db.query(TrvPlan)
        .filter(TrvPlan.id == plan_id, TrvPlan.tenant_id == tenant_id, TrvPlan.deleted_at.is_(None))
        .first()
    )
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel plan not found.")

    rates = (
        db.query(TrvPlanRate)
        .filter(TrvPlanRate.plan_id == plan.id, TrvPlanRate.tenant_id == tenant_id, TrvPlanRate.deleted_at.is_(None))
        .all()
    )
    addons = (
        db.query(TrvPlanAddon)
        .filter(TrvPlanAddon.plan_id == plan.id, TrvPlanAddon.tenant_id == tenant_id, TrvPlanAddon.deleted_at.is_(None))
        .all()
    )
    return calculate_travel_quote(
        plan=plan,
        rates=rates,
        addons=addons,
        trip_type=trip_type,
        region=region,
        trip_start_date=trip_start_date,
        trip_end_date=trip_end_date,
        traveler_ages=traveler_ages,
        selected_addon_ids=selected_addon_ids,
        as_of=as_of,
    )
