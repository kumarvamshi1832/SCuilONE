"""Travel Insurance Catalog service (Plans, Rates with overlap validation, Add-ons, Compare & Plan Customers)."""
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
from app.models.travel import TrvPlan, TrvPlanAddon, TrvPlanRate, TrvPolicy
from app.schemas.travel import (
    TrvPlanAddonCreate,
    TrvPlanAddonUpdate,
    TrvPlanCompareRequest,
    TrvPlanCreate,
    TrvPlanRateCreate,
    TrvPlanRateUpdate,
    TrvPlanUpdate,
)
from app.services.audit_service import log_audit
from app.services.travel_quote_service import price_travel_plan_from_db

TWO_DP = Decimal("0.01")
LOCKED_RATING_FIELDS = ("trip_type", "region", "currency", "sum_insured_amount", "deductible_amount", "schengen_compliant", "max_trip_days", "gst_percent")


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
    region: str | None = None,
    trip_type: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(TrvPlan).filter(TrvPlan.tenant_id == tenant_id, TrvPlan.deleted_at.is_(None))
    if status_filter:
        q = q.filter(TrvPlan.status == status_filter)
    if region:
        q = q.filter(TrvPlan.region == region)
    if trip_type:
        q = q.filter(TrvPlan.trip_type == trip_type)
    return _paginate(q.order_by(TrvPlan.created_at.desc()), page, page_size)


def get_plan(db: Session, tenant_id: UUID, plan_id: UUID) -> TrvPlan:
    plan = (
        db.query(TrvPlan)
        .filter(TrvPlan.id == plan_id, TrvPlan.tenant_id == tenant_id, TrvPlan.deleted_at.is_(None))
        .first()
    )
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel plan not found.")
    return plan


def create_plan(db: Session, tenant_id: UUID, user_id: UUID, data: TrvPlanCreate) -> TrvPlan:
    plan = TrvPlan(
        tenant_id=tenant_id,
        name=data.name.strip(),
        plan_code=data.plan_code.strip().upper(),
        trip_type=data.trip_type,
        region=data.region,
        currency=data.currency,
        sum_insured_amount=_q2(data.sum_insured_amount),
        deductible_amount=_q2(data.deductible_amount),
        schengen_compliant=data.schengen_compliant,
        max_trip_days=data.max_trip_days,
        gst_percent=_q2(data.gst_percent),
        exclusions=data.exclusions,
        status="draft",
        is_active=True,
    )
    db.add(plan)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A travel plan with this plan_code already exists.")
    log_audit(db, tenant_id, user_id, "CREATE", "trv_plans", plan.id, f"Created travel plan {plan.plan_code}.")
    db.commit()
    db.refresh(plan)
    return plan


def update_plan(db: Session, tenant_id: UUID, user_id: UUID, plan_id: UUID, data: TrvPlanUpdate) -> TrvPlan:
    plan = get_plan(db, tenant_id, plan_id)
    updates = data.model_dump(exclude_unset=True)
    if plan.status == "active":
        locked = [k for k in LOCKED_RATING_FIELDS if k in updates and updates[k] is not None]
        if locked:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Cannot edit rating fields ({', '.join(locked)}) on an active travel plan.",
            )
    for k, v in updates.items():
        setattr(plan, k, v)
    plan.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "trv_plans", plan.id, f"Updated travel plan {plan.plan_code}.")
    db.commit()
    db.refresh(plan)
    return plan


def activate_plan(db: Session, tenant_id: UUID, user_id: UUID, plan_id: UUID) -> TrvPlan:
    plan = get_plan(db, tenant_id, plan_id)
    if plan.status != "draft":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Only draft plans can be activated (current: '{plan.status}').")
    has_rate = (
        db.query(TrvPlanRate.id)
        .filter(TrvPlanRate.plan_id == plan.id, TrvPlanRate.tenant_id == tenant_id, TrvPlanRate.is_active.is_(True), TrvPlanRate.deleted_at.is_(None))
        .first()
    )
    if not has_rate:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="At least one active travel rate is required before activating the plan.")
    plan.status = "active"
    plan.is_active = True
    plan.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "trv_plans", plan.id, f"Activated travel plan {plan.plan_code}.")
    db.commit()
    db.refresh(plan)
    return plan


def archive_plan(db: Session, tenant_id: UUID, user_id: UUID, plan_id: UUID) -> TrvPlan:
    plan = get_plan(db, tenant_id, plan_id)
    if plan.status != "active":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Only active plans can be archived (current: '{plan.status}').")
    plan.status = "archived"
    plan.is_active = False
    plan.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "trv_plans", plan.id, f"Archived travel plan {plan.plan_code}.")
    db.commit()
    db.refresh(plan)
    return plan


# ─── Rates ──────────────────────────────────────────────────────────────────
def _check_rate_overlap(
    db: Session,
    tenant_id: UUID,
    *,
    plan_id: UUID,
    region: str,
    min_age: int,
    max_age: int,
    min_days: int,
    max_days: int,
    effective_from,
    effective_to,
    exclude_rate_id: UUID | None = None,
) -> None:
    if max_age < min_age:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="max_age must be >= min_age.")
    if max_days < min_days:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="max_days must be >= min_days.")
    if effective_to is not None and effective_to < effective_from:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="effective_to must be >= effective_from.")

    q = db.query(TrvPlanRate).filter(
        TrvPlanRate.tenant_id == tenant_id,
        TrvPlanRate.plan_id == plan_id,
        TrvPlanRate.region == region,
        TrvPlanRate.deleted_at.is_(None),
        TrvPlanRate.min_age <= max_age,
        TrvPlanRate.max_age >= min_age,
        TrvPlanRate.min_days <= max_days,
        TrvPlanRate.max_days >= min_days,
    )
    if effective_to is not None:
        q = q.filter(TrvPlanRate.effective_from <= effective_to)
    q = q.filter(or_(TrvPlanRate.effective_to.is_(None), TrvPlanRate.effective_to >= effective_from))
    if exclude_rate_id is not None:
        q = q.filter(TrvPlanRate.id != exclude_rate_id)
    if q.first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Overlapping travel rate band already exists for this plan and region.",
        )


def list_rates(db: Session, tenant_id: UUID, *, plan_id: UUID | None = None, region: str | None = None, page: int = 1, page_size: int = 20) -> dict:
    q = db.query(TrvPlanRate).filter(TrvPlanRate.tenant_id == tenant_id, TrvPlanRate.deleted_at.is_(None))
    if plan_id:
        q = q.filter(TrvPlanRate.plan_id == plan_id)
    if region:
        q = q.filter(TrvPlanRate.region == region)
    return _paginate(q.order_by(TrvPlanRate.created_at.desc()), page, page_size)


def create_rate(db: Session, tenant_id: UUID, user_id: UUID, data: TrvPlanRateCreate) -> TrvPlanRate:
    get_plan(db, tenant_id, data.plan_id)
    _check_rate_overlap(
        db, tenant_id,
        plan_id=data.plan_id, region=data.region,
        min_age=data.min_age, max_age=data.max_age,
        min_days=data.min_days, max_days=data.max_days,
        effective_from=data.effective_from, effective_to=data.effective_to,
    )
    rate = TrvPlanRate(
        tenant_id=tenant_id,
        plan_id=data.plan_id,
        region=data.region,
        min_age=data.min_age,
        max_age=data.max_age,
        min_days=data.min_days,
        max_days=data.max_days,
        pricing_type=data.pricing_type,
        rate_amount=_q2(data.rate_amount),
        effective_from=data.effective_from,
        effective_to=data.effective_to,
        is_active=True,
    )
    db.add(rate)
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "trv_plan_rates", rate.id, f"Created travel rate for plan {data.plan_id}.")
    db.commit()
    db.refresh(rate)
    return rate


def update_rate(db: Session, tenant_id: UUID, user_id: UUID, rate_id: UUID, data: TrvPlanRateUpdate) -> TrvPlanRate:
    rate = (
        db.query(TrvPlanRate)
        .filter(TrvPlanRate.id == rate_id, TrvPlanRate.tenant_id == tenant_id, TrvPlanRate.deleted_at.is_(None))
        .first()
    )
    if not rate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel rate not found.")
    updates = data.model_dump(exclude_unset=True)
    _check_rate_overlap(
        db, tenant_id,
        plan_id=rate.plan_id, region=rate.region,
        min_age=updates.get("min_age", rate.min_age),
        max_age=updates.get("max_age", rate.max_age),
        min_days=updates.get("min_days", rate.min_days),
        max_days=updates.get("max_days", rate.max_days),
        effective_from=updates.get("effective_from", rate.effective_from),
        effective_to=updates.get("effective_to", rate.effective_to),
        exclude_rate_id=rate.id,
    )
    for k, v in updates.items():
        setattr(rate, k, v)
    rate.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "trv_plan_rates", rate.id, f"Updated travel rate {rate.id}.")
    db.commit()
    db.refresh(rate)
    return rate


def delete_rate(db: Session, tenant_id: UUID, user_id: UUID, rate_id: UUID) -> None:
    rate = (
        db.query(TrvPlanRate)
        .filter(TrvPlanRate.id == rate_id, TrvPlanRate.tenant_id == tenant_id, TrvPlanRate.deleted_at.is_(None))
        .first()
    )
    if not rate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel rate not found.")
    rate.deleted_at = utcnow_naive()
    rate.deleted_by = user_id
    rate.is_active = False
    log_audit(db, tenant_id, user_id, "DELETE", "trv_plan_rates", rate.id, f"Soft-deleted travel rate {rate.id}.")
    db.commit()


# ─── Add-ons ────────────────────────────────────────────────────────────────
def list_addons(db: Session, tenant_id: UUID, *, plan_id: UUID | None = None, page: int = 1, page_size: int = 20) -> dict:
    q = db.query(TrvPlanAddon).filter(TrvPlanAddon.tenant_id == tenant_id, TrvPlanAddon.deleted_at.is_(None))
    if plan_id:
        q = q.filter(TrvPlanAddon.plan_id == plan_id)
    return _paginate(q.order_by(TrvPlanAddon.created_at.desc()), page, page_size)


def create_addon(db: Session, tenant_id: UUID, user_id: UUID, data: TrvPlanAddonCreate) -> TrvPlanAddon:
    get_plan(db, tenant_id, data.plan_id)
    addon = TrvPlanAddon(
        tenant_id=tenant_id,
        plan_id=data.plan_id,
        addon_code=data.addon_code.strip().lower(),
        name=data.name.strip(),
        pricing_type=data.pricing_type,
        amount=_q2(data.amount),
        is_mandatory=data.is_mandatory,
        is_active=True,
    )
    db.add(addon)
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "trv_plan_addons", addon.id, f"Created travel addon {addon.addon_code}.")
    db.commit()
    db.refresh(addon)
    return addon


def update_addon(db: Session, tenant_id: UUID, user_id: UUID, addon_id: UUID, data: TrvPlanAddonUpdate) -> TrvPlanAddon:
    addon = (
        db.query(TrvPlanAddon)
        .filter(TrvPlanAddon.id == addon_id, TrvPlanAddon.tenant_id == tenant_id, TrvPlanAddon.deleted_at.is_(None))
        .first()
    )
    if not addon:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel addon not found.")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(addon, k, v)
    addon.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "trv_plan_addons", addon.id, f"Updated travel addon {addon.addon_code}.")
    db.commit()
    db.refresh(addon)
    return addon


def delete_addon(db: Session, tenant_id: UUID, user_id: UUID, addon_id: UUID) -> None:
    addon = (
        db.query(TrvPlanAddon)
        .filter(TrvPlanAddon.id == addon_id, TrvPlanAddon.tenant_id == tenant_id, TrvPlanAddon.deleted_at.is_(None))
        .first()
    )
    if not addon:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel addon not found.")
    addon.deleted_at = utcnow_naive()
    addon.deleted_by = user_id
    addon.is_active = False
    log_audit(db, tenant_id, user_id, "DELETE", "trv_plan_addons", addon.id, f"Soft-deleted travel addon {addon.addon_code}.")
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
        db.query(TrvPolicy, InsCustomer)
        .join(InsCustomer, InsCustomer.id == TrvPolicy.customer_id)
        .filter(
            TrvPolicy.tenant_id == tenant_id,
            TrvPolicy.plan_id == plan_id,
            TrvPolicy.deleted_at.is_(None),
            InsCustomer.deleted_at.is_(None),
        )
    )
    if status_filter:
        q = q.filter(TrvPolicy.status == status_filter)
    if agency_id:
        q = q.filter(TrvPolicy.agency_id == agency_id)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        q = q.filter(
            or_(
                InsCustomer.full_name.ilike(pat),
                TrvPolicy.policy_number.ilike(pat),
                TrvPolicy.destination_country.ilike(pat),
            )
        )
    total = q.count()
    rows = q.order_by(TrvPolicy.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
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
            "destination_country": pol.destination_country,
            "trip_start_date": pol.trip_start_date,
            "trip_end_date": pol.trip_end_date,
            "total_premium": pol.total_premium,
        }
        for pol, cust in rows
    ]
    pages = max(1, math.ceil(total / page_size)) if total else 1
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages}


def compare_travel_plans(db: Session, tenant_id: UUID, payload: TrvPlanCompareRequest) -> dict:
    items: list[dict] = []
    for pid in payload.plan_ids:
        plan = get_plan(db, tenant_id, pid)
        addons_count = (
            db.query(TrvPlanAddon.id)
            .filter(TrvPlanAddon.plan_id == plan.id, TrvPlanAddon.tenant_id == tenant_id, TrvPlanAddon.is_active.is_(True), TrvPlanAddon.deleted_at.is_(None))
            .count()
        )
        entry = {
            "plan_id": plan.id,
            "plan_code": plan.plan_code,
            "plan_name": plan.name,
            "status": plan.status,
            "trip_type": plan.trip_type,
            "region": plan.region,
            "currency": plan.currency,
            "sum_insured_amount": _q2(Decimal(str(plan.sum_insured_amount))),
            "deductible_amount": _q2(Decimal(str(plan.deductible_amount or 0))),
            "schengen_compliant": bool(plan.schengen_compliant),
            "max_trip_days": int(plan.max_trip_days),
            "addons_count": int(addons_count),
            "base_premium": None,
            "addons_total": None,
            "gst_percent": _q2(Decimal(str(plan.gst_percent or 0))),
            "gst_amount": None,
            "total_payable": None,
            "error": None,
        }
        try:
            q = price_travel_plan_from_db(
                db, tenant_id=tenant_id, plan_id=plan.id,
                trip_type=payload.trip_type, region=payload.region,
                trip_start_date=payload.trip_start_date, trip_end_date=payload.trip_end_date,
                traveler_ages=payload.traveler_ages, as_of=payload.as_of,
            )
            entry["base_premium"] = q["base_premium"]
            entry["addons_total"] = q["addons_total"]
            entry["gst_amount"] = q["gst_amount"]
            entry["total_payable"] = q["total_payable"]
        except HTTPException as exc:
            entry["error"] = str(exc.detail)
        items.append(entry)
    return {"items": items}
