"""Pure deterministic Motor / Vehicle Insurance quote engine (Decimal ROUND_HALF_UP, no AI)."""
from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.motor import MotorPlan, MotorPlanAddon, MotorPlanRate

TWO_DP = Decimal("0.01")
VALID_NCB_VALUES = (0, 20, 25, 35, 45, 50)


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def calculate_motor_quote(
    *,
    plan: MotorPlan,
    rates: list[MotorPlanRate],
    addons: list[MotorPlanAddon],
    vehicle_type: str,
    fuel_type: str,
    engine_cc: int,
    manufacturing_year: int,
    zone: str,
    idv_amount: Decimal,
    ncb_percent: int = 0,
    selected_addon_ids: list[UUID] | None = None,
    as_of: date | None = None,
) -> dict:
    """Pure deterministic motor premium calculation."""
    if not plan.is_active or plan.status != "active":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Motor plan '{plan.plan_code}' is not active.",
        )
    if ncb_percent not in VALID_NCB_VALUES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid ncb_percent '{ncb_percent}'. Allowed: {VALID_NCB_VALUES}.",
        )
    if plan.vehicle_type != vehicle_type:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Plan '{plan.plan_code}' is for '{plan.vehicle_type}', not '{vehicle_type}'.",
        )

    ref_year = (as_of or date.today()).year
    vehicle_age = max(0, ref_year - manufacturing_year)

    matched_rate = None
    for r in rates:
        if r.deleted_at is not None or not r.is_active:
            continue
        if (
            r.vehicle_type == vehicle_type
            and r.fuel_type == fuel_type
            and r.zone == zone
            and r.cc_min <= engine_cc <= r.cc_max
            and r.vehicle_age_min <= vehicle_age <= r.vehicle_age_max
        ):
            matched_rate = r
            break

    if matched_rate is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"No active motor rate for vehicle_type={vehicle_type}, fuel={fuel_type}, "
                f"zone={zone}, cc={engine_cc}, vehicle_age={vehicle_age}."
            ),
        )

    idv_q = _q2(Decimal(str(idv_amount)))
    tp_base = _q2(Decimal(str(matched_rate.tp_base_premium)))
    od_rate = Decimal(str(matched_rate.od_rate_percent))
    ncb_dec = Decimal(str(ncb_percent))

    if plan.cover_type == "third_party":
        tp_premium = tp_base
        od_premium = Decimal("0.00")
        ncb_discount = Decimal("0.00")
    elif plan.cover_type == "own_damage":
        tp_premium = Decimal("0.00")
        od_premium = _q2(idv_q * od_rate / Decimal("100.00"))
        ncb_discount = _q2(od_premium * ncb_dec / Decimal("100.00"))
    else:  # comprehensive
        tp_premium = tp_base
        od_premium = _q2(idv_q * od_rate / Decimal("100.00"))
        ncb_discount = _q2(od_premium * ncb_dec / Decimal("100.00"))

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
            price = _q2(Decimal(str(ad.pricing_value)))
        else:
            price = _q2(idv_q * Decimal(str(ad.pricing_value)) / Decimal("100.00"))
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

    taxable = _q2(tp_premium + (od_premium - ncb_discount) + addons_total)
    gst_pct = _q2(Decimal(str(plan.gst_percent or 0)))
    gst_amount = _q2(taxable * gst_pct / Decimal("100.00"))
    total_payable = _q2(taxable + gst_amount)

    return {
        "plan_id": plan.id,
        "plan_code": plan.plan_code,
        "plan_name": plan.name,
        "vehicle_type": vehicle_type,
        "cover_type": plan.cover_type,
        "fuel_type": fuel_type,
        "zone": zone,
        "engine_cc": engine_cc,
        "vehicle_age": vehicle_age,
        "idv_amount": idv_q,
        "ncb_percent": ncb_percent,
        "tp_premium": tp_premium,
        "od_premium": od_premium,
        "ncb_discount_amount": ncb_discount,
        "addons_total": addons_total,
        "taxable_amount": taxable,
        "gst_percent": gst_pct,
        "gst_amount": gst_amount,
        "total_payable": total_payable,
        "selected_addons": included_addons,
    }


def price_motor_plan_from_db(
    db: Session,
    *,
    tenant_id: UUID,
    plan_id: UUID,
    vehicle_type: str,
    fuel_type: str,
    engine_cc: int,
    manufacturing_year: int,
    zone: str,
    idv_amount: Decimal,
    ncb_percent: int = 0,
    selected_addon_ids: list[UUID] | None = None,
    as_of: date | None = None,
) -> dict:
    plan = (
        db.query(MotorPlan)
        .filter(MotorPlan.id == plan_id, MotorPlan.tenant_id == tenant_id, MotorPlan.deleted_at.is_(None))
        .first()
    )
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor plan not found.")

    rates = (
        db.query(MotorPlanRate)
        .filter(MotorPlanRate.plan_id == plan.id, MotorPlanRate.tenant_id == tenant_id, MotorPlanRate.deleted_at.is_(None))
        .all()
    )
    addons = (
        db.query(MotorPlanAddon)
        .filter(MotorPlanAddon.plan_id == plan.id, MotorPlanAddon.tenant_id == tenant_id, MotorPlanAddon.deleted_at.is_(None))
        .all()
    )
    return calculate_motor_quote(
        plan=plan,
        rates=rates,
        addons=addons,
        vehicle_type=vehicle_type,
        fuel_type=fuel_type,
        engine_cc=engine_cc,
        manufacturing_year=manufacturing_year,
        zone=zone,
        idv_amount=idv_amount,
        ncb_percent=ncb_percent,
        selected_addon_ids=selected_addon_ids,
        as_of=as_of,
    )
