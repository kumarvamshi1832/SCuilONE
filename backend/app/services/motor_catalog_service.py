"""Motor Insurance Catalog service (Plans, Rates with overlap validation, Add-ons, Plan Customers & Compare)."""
from __future__ import annotations

import math
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.insurance import InsCustomer
from app.models.motor import MotorPlan, MotorPlanAddon, MotorPlanRate, MotorPolicy
from app.schemas.motor import (
    MotorPlanAddonCreate,
    MotorPlanAddonUpdate,
    MotorPlanCompareRequest,
    MotorPlanCreate,
    MotorPlanRateCreate,
    MotorPlanRateUpdate,
    MotorPlanUpdate,
)
from app.services.audit_service import log_audit
from app.services.motor_quote_service import price_motor_plan_from_db

TWO_DP = Decimal("0.01")
LOCKED_RATING_FIELDS = ("vehicle_type", "cover_type", "gst_percent", "compulsory_deductible", "pa_owner_driver_cover")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _paginate(query, page: int, page_size: int) -> dict:
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    pages = max(1, math.ceil(total / page_size)) if total else 1
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages}


# ─── Plans ──────────────────────────────────────────────────────────────────
def list_plans(
    db: Session,
    tenant_id: UUID,
    *,
    status_filter: str | None = None,
    vehicle_type: str | None = None,
    cover_type: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(MotorPlan).filter(MotorPlan.tenant_id == tenant_id, MotorPlan.deleted_at.is_(None))
    if status_filter:
        q = q.filter(MotorPlan.status == status_filter)
    if vehicle_type:
        q = q.filter(MotorPlan.vehicle_type == vehicle_type)
    if cover_type:
        q = q.filter(MotorPlan.cover_type == cover_type)
    return _paginate(q.order_by(MotorPlan.created_at.desc()), page, page_size)


def get_plan(db: Session, tenant_id: UUID, plan_id: UUID) -> MotorPlan:
    plan = (
        db.query(MotorPlan)
        .filter(MotorPlan.id == plan_id, MotorPlan.tenant_id == tenant_id, MotorPlan.deleted_at.is_(None))
        .first()
    )
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor plan not found.")
    return plan


def create_plan(db: Session, tenant_id: UUID, user_id: UUID, data: MotorPlanCreate) -> MotorPlan:
    plan = MotorPlan(
        tenant_id=tenant_id,
        name=data.name.strip(),
        plan_code=data.plan_code.strip().upper(),
        status="draft",
        vehicle_type=data.vehicle_type,
        cover_type=data.cover_type,
        gst_percent=_q2(data.gst_percent),
        compulsory_deductible=_q2(data.compulsory_deductible),
        zero_dep_available=data.zero_dep_available,
        pa_owner_driver_cover=_q2(data.pa_owner_driver_cover),
        exclusions=data.exclusions,
        is_active=True,
    )
    db.add(plan)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A motor plan with this plan_code already exists.")
    log_audit(db, tenant_id, user_id, "CREATE", "motor_plans", plan.id, f"Created motor plan {plan.plan_code}.")
    db.commit()
    db.refresh(plan)
    return plan


def update_plan(db: Session, tenant_id: UUID, user_id: UUID, plan_id: UUID, data: MotorPlanUpdate) -> MotorPlan:
    plan = get_plan(db, tenant_id, plan_id)
    updates = data.model_dump(exclude_unset=True)
    if plan.status == "active":
        locked = [k for k in LOCKED_RATING_FIELDS if k in updates and updates[k] is not None]
        if locked:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot edit rating fields ({', '.join(locked)}) on an active motor plan.",
            )
    for k, v in updates.items():
        setattr(plan, k, v)
    plan.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_plans", plan.id, f"Updated motor plan {plan.plan_code}.")
    db.commit()
    db.refresh(plan)
    return plan


def activate_plan(db: Session, tenant_id: UUID, user_id: UUID, plan_id: UUID) -> MotorPlan:
    plan = get_plan(db, tenant_id, plan_id)
    if plan.status != "draft":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Only draft plans can be activated (current: '{plan.status}').")
    has_rate = (
        db.query(MotorPlanRate.id)
        .filter(MotorPlanRate.plan_id == plan.id, MotorPlanRate.tenant_id == tenant_id, MotorPlanRate.is_active.is_(True), MotorPlanRate.deleted_at.is_(None))
        .first()
    )
    if not has_rate:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="At least one active motor rate is required before activating the plan.")
    plan.status = "active"
    plan.is_active = True
    plan.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_plans", plan.id, f"Activated motor plan {plan.plan_code}.")
    db.commit()
    db.refresh(plan)
    return plan


def retire_plan(db: Session, tenant_id: UUID, user_id: UUID, plan_id: UUID) -> MotorPlan:
    plan = get_plan(db, tenant_id, plan_id)
    if plan.status != "active":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Only active plans can be retired (current: '{plan.status}').")
    plan.status = "retired"
    plan.is_active = False
    plan.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_plans", plan.id, f"Retired motor plan {plan.plan_code}.")
    db.commit()
    db.refresh(plan)
    return plan


# ─── Rates ──────────────────────────────────────────────────────────────────
def _check_rate_overlap(
    db: Session,
    tenant_id: UUID,
    *,
    plan_id: UUID,
    vehicle_type: str,
    fuel_type: str,
    zone: str,
    cc_min: int,
    cc_max: int,
    vehicle_age_min: int,
    vehicle_age_max: int,
    exclude_rate_id: UUID | None = None,
) -> None:
    if cc_max < cc_min:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="cc_max must be >= cc_min.")
    if vehicle_age_max < vehicle_age_min:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="vehicle_age_max must be >= vehicle_age_min.")
    q = db.query(MotorPlanRate).filter(
        MotorPlanRate.tenant_id == tenant_id,
        MotorPlanRate.plan_id == plan_id,
        MotorPlanRate.vehicle_type == vehicle_type,
        MotorPlanRate.fuel_type == fuel_type,
        MotorPlanRate.zone == zone,
        MotorPlanRate.deleted_at.is_(None),
        MotorPlanRate.cc_min <= cc_max,
        MotorPlanRate.cc_max >= cc_min,
        MotorPlanRate.vehicle_age_min <= vehicle_age_max,
        MotorPlanRate.vehicle_age_max >= vehicle_age_min,
    )
    if exclude_rate_id is not None:
        q = q.filter(MotorPlanRate.id != exclude_rate_id)
    if q.first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Overlapping motor rate band already exists for this plan, vehicle_type, fuel_type, and zone.",
        )


def list_rates(
    db: Session,
    tenant_id: UUID,
    *,
    plan_id: UUID | None = None,
    fuel_type: str | None = None,
    zone: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(MotorPlanRate).filter(MotorPlanRate.tenant_id == tenant_id, MotorPlanRate.deleted_at.is_(None))
    if plan_id:
        q = q.filter(MotorPlanRate.plan_id == plan_id)
    if fuel_type:
        q = q.filter(MotorPlanRate.fuel_type == fuel_type)
    if zone:
        q = q.filter(MotorPlanRate.zone == zone)
    return _paginate(q.order_by(MotorPlanRate.created_at.desc()), page, page_size)


def create_rate(db: Session, tenant_id: UUID, user_id: UUID, data: MotorPlanRateCreate) -> MotorPlanRate:
    get_plan(db, tenant_id, data.plan_id)
    _check_rate_overlap(
        db,
        tenant_id,
        plan_id=data.plan_id,
        vehicle_type=data.vehicle_type,
        fuel_type=data.fuel_type,
        zone=data.zone,
        cc_min=data.cc_min,
        cc_max=data.cc_max,
        vehicle_age_min=data.vehicle_age_min,
        vehicle_age_max=data.vehicle_age_max,
    )
    rate = MotorPlanRate(
        tenant_id=tenant_id,
        plan_id=data.plan_id,
        vehicle_type=data.vehicle_type,
        fuel_type=data.fuel_type,
        cc_min=data.cc_min,
        cc_max=data.cc_max,
        vehicle_age_min=data.vehicle_age_min,
        vehicle_age_max=data.vehicle_age_max,
        zone=data.zone,
        tp_base_premium=_q2(data.tp_base_premium),
        od_rate_percent=_q2(data.od_rate_percent),
        is_active=True,
    )
    db.add(rate)
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "motor_plan_rates", rate.id, f"Created motor rate for plan {data.plan_id}.")
    db.commit()
    db.refresh(rate)
    return rate


def update_rate(db: Session, tenant_id: UUID, user_id: UUID, rate_id: UUID, data: MotorPlanRateUpdate) -> MotorPlanRate:
    rate = (
        db.query(MotorPlanRate)
        .filter(MotorPlanRate.id == rate_id, MotorPlanRate.tenant_id == tenant_id, MotorPlanRate.deleted_at.is_(None))
        .first()
    )
    if not rate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor rate not found.")
    updates = data.model_dump(exclude_unset=True)
    _check_rate_overlap(
        db,
        tenant_id,
        plan_id=rate.plan_id,
        vehicle_type=rate.vehicle_type,
        fuel_type=rate.fuel_type,
        zone=rate.zone,
        cc_min=updates.get("cc_min", rate.cc_min),
        cc_max=updates.get("cc_max", rate.cc_max),
        vehicle_age_min=updates.get("vehicle_age_min", rate.vehicle_age_min),
        vehicle_age_max=updates.get("vehicle_age_max", rate.vehicle_age_max),
        exclude_rate_id=rate.id,
    )
    for k, v in updates.items():
        setattr(rate, k, v)
    rate.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_plan_rates", rate.id, f"Updated motor rate {rate.id}.")
    db.commit()
    db.refresh(rate)
    return rate


def delete_rate(db: Session, tenant_id: UUID, user_id: UUID, rate_id: UUID) -> None:
    rate = (
        db.query(MotorPlanRate)
        .filter(MotorPlanRate.id == rate_id, MotorPlanRate.tenant_id == tenant_id, MotorPlanRate.deleted_at.is_(None))
        .first()
    )
    if not rate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor rate not found.")
    rate.deleted_at = utcnow_naive()
    rate.deleted_by = user_id
    rate.is_active = False
    log_audit(db, tenant_id, user_id, "DELETE", "motor_plan_rates", rate.id, f"Soft-deleted motor rate {rate.id}.")
    db.commit()


# ─── Add-ons ────────────────────────────────────────────────────────────────
def list_addons(
    db: Session,
    tenant_id: UUID,
    *,
    plan_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(MotorPlanAddon).filter(MotorPlanAddon.tenant_id == tenant_id, MotorPlanAddon.deleted_at.is_(None))
    if plan_id:
        q = q.filter(MotorPlanAddon.plan_id == plan_id)
    return _paginate(q.order_by(MotorPlanAddon.created_at.desc()), page, page_size)


def create_addon(db: Session, tenant_id: UUID, user_id: UUID, data: MotorPlanAddonCreate) -> MotorPlanAddon:
    get_plan(db, tenant_id, data.plan_id)
    addon = MotorPlanAddon(
        tenant_id=tenant_id,
        plan_id=data.plan_id,
        name=data.name.strip(),
        addon_code=data.addon_code,
        pricing_type=data.pricing_type,
        pricing_value=_q2(data.pricing_value),
        is_mandatory=data.is_mandatory,
        is_active=True,
    )
    db.add(addon)
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "motor_plan_addons", addon.id, f"Created motor addon {addon.addon_code}.")
    db.commit()
    db.refresh(addon)
    return addon


def update_addon(db: Session, tenant_id: UUID, user_id: UUID, addon_id: UUID, data: MotorPlanAddonUpdate) -> MotorPlanAddon:
    addon = (
        db.query(MotorPlanAddon)
        .filter(MotorPlanAddon.id == addon_id, MotorPlanAddon.tenant_id == tenant_id, MotorPlanAddon.deleted_at.is_(None))
        .first()
    )
    if not addon:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor addon not found.")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(addon, k, v)
    addon.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_plan_addons", addon.id, f"Updated motor addon {addon.addon_code}.")
    db.commit()
    db.refresh(addon)
    return addon


def delete_addon(db: Session, tenant_id: UUID, user_id: UUID, addon_id: UUID) -> None:
    addon = (
        db.query(MotorPlanAddon)
        .filter(MotorPlanAddon.id == addon_id, MotorPlanAddon.tenant_id == tenant_id, MotorPlanAddon.deleted_at.is_(None))
        .first()
    )
    if not addon:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor addon not found.")
    addon.deleted_at = utcnow_naive()
    addon.deleted_by = user_id
    addon.is_active = False
    log_audit(db, tenant_id, user_id, "DELETE", "motor_plan_addons", addon.id, f"Soft-deleted motor addon {addon.addon_code}.")
    db.commit()


# ─── Plan Customers & Compare ───────────────────────────────────────────────
def list_plan_customers(
    db: Session,
    tenant_id: UUID,
    plan_id: UUID,
    *,
    status_filter: str | None = None,
    agency_id: UUID | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    get_plan(db, tenant_id, plan_id)
    q = (
        db.query(MotorPolicy, InsCustomer)
        .join(InsCustomer, InsCustomer.id == MotorPolicy.customer_id)
        .filter(
            MotorPolicy.tenant_id == tenant_id,
            MotorPolicy.plan_id == plan_id,
            MotorPolicy.deleted_at.is_(None),
            InsCustomer.deleted_at.is_(None),
        )
    )
    if status_filter:
        q = q.filter(MotorPolicy.status == status_filter)
    if agency_id:
        q = q.filter(MotorPolicy.agency_id == agency_id)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        q = q.filter(
            or_(
                InsCustomer.full_name.ilike(pat),
                MotorPolicy.policy_number.ilike(pat),
                MotorPolicy.registration_number.ilike(pat),
            )
        )
    total = q.count()
    rows = q.order_by(MotorPolicy.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    items = [
        {
            "policy_id": pol.id,
            "policy_number": pol.policy_number,
            "policy_status": pol.status,
            "payment_status": pol.payment_status,
            "customer_id": cust.id,
            "customer_name": cust.full_name,
            "customer_email": cust.email,
            "agency_id": pol.agency_id,
            "registration_number": pol.registration_number,
            "idv_amount": pol.idv_amount,
            "annual_premium": pol.annual_premium,
            "start_date": pol.start_date,
            "end_date": pol.end_date,
        }
        for pol, cust in rows
    ]
    pages = max(1, math.ceil(total / page_size)) if total else 1
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages}


def compare_motor_plans(db: Session, tenant_id: UUID, payload: MotorPlanCompareRequest) -> dict:
    items: list[dict] = []
    for pid in payload.plan_ids:
        plan = get_plan(db, tenant_id, pid)
        addons_count = (
            db.query(MotorPlanAddon.id)
            .filter(
                MotorPlanAddon.plan_id == plan.id,
                MotorPlanAddon.tenant_id == tenant_id,
                MotorPlanAddon.is_active.is_(True),
                MotorPlanAddon.deleted_at.is_(None),
            )
            .count()
        )
        entry = {
            "plan_id": plan.id,
            "plan_code": plan.plan_code,
            "plan_name": plan.name,
            "status": plan.status,
            "vehicle_type": plan.vehicle_type,
            "cover_type": plan.cover_type,
            "compulsory_deductible": _q2(Decimal(str(plan.compulsory_deductible or 0))),
            "zero_dep_available": bool(plan.zero_dep_available),
            "pa_owner_driver_cover": _q2(Decimal(str(plan.pa_owner_driver_cover or 0))),
            "addons_count": int(addons_count),
            "tp_premium": None,
            "od_premium": None,
            "ncb_discount_amount": None,
            "addons_total": None,
            "gst_percent": _q2(Decimal(str(plan.gst_percent or 0))),
            "gst_amount": None,
            "total_payable": None,
            "error": None,
        }
        try:
            q = price_motor_plan_from_db(
                db,
                tenant_id=tenant_id,
                plan_id=plan.id,
                vehicle_type=payload.vehicle_type,
                fuel_type=payload.fuel_type,
                engine_cc=payload.engine_cc,
                manufacturing_year=payload.manufacturing_year,
                zone=payload.zone,
                idv_amount=payload.idv_amount,
                ncb_percent=payload.ncb_percent,
                as_of=payload.as_of,
            )
            entry["tp_premium"] = q["tp_premium"]
            entry["od_premium"] = q["od_premium"]
            entry["ncb_discount_amount"] = q["ncb_discount_amount"]
            entry["addons_total"] = q["addons_total"]
            entry["gst_amount"] = q["gst_amount"]
            entry["total_payable"] = q["total_payable"]
        except HTTPException as exc:
            entry["error"] = str(exc.detail)
        items.append(entry)
    return {"items": items}
