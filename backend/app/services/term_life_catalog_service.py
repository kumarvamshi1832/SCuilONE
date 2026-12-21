"""Business rules & CRUD services for Term Life catalog (Plans, Rates, Riders)."""
from __future__ import annotations

import math
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.mixins import soft_delete_record
from app.models.term_life import TlPlan, TlPlanRate, TlPlanRider
from app.schemas.term_life import (
    TlPlanCreate,
    TlPlanRateCreate,
    TlPlanRateUpdate,
    TlPlanRiderCreate,
    TlPlanRiderUpdate,
    TlPlanUpdate,
)
from app.services.audit_service import log_audit

RATING_RELEVANT_TL_FIELDS = {
    "plan_code",
    "term_min_years",
    "term_max_years",
    "min_entry_age",
    "max_entry_age",
    "sum_assured_options",
    "gst_percent",
    "suicide_clause_months",
    "contestability_years",
}


def _paginate(query, page: int, page_size: int) -> dict:
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    pages = max(1, math.ceil(total / page_size)) if total else 1
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages}


def _flush_409(db: Session, msg: str) -> None:
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=msg)


def _commit_409(db: Session, msg: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=msg)


# ─── Plans ──────────────────────────────────────────────────────────────────
def list_plans(
    db: Session,
    tenant_id: UUID,
    *,
    status_filter: str | None = None,
    is_active: bool | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(TlPlan).filter(TlPlan.tenant_id == tenant_id, TlPlan.deleted_at.is_(None))
    if status_filter:
        q = q.filter(TlPlan.status == status_filter)
    if is_active is not None:
        q = q.filter(TlPlan.is_active.is_(is_active))
    if search and search.strip():
        term = f"%{search.strip()}%"
        q = q.filter(or_(TlPlan.name.ilike(term), TlPlan.plan_code.ilike(term)))
    return _paginate(q.order_by(TlPlan.created_at.desc()), page, page_size)


def get_plan(db: Session, tenant_id: UUID, plan_id: UUID) -> TlPlan:
    plan = (
        db.query(TlPlan)
        .filter(TlPlan.id == plan_id, TlPlan.tenant_id == tenant_id, TlPlan.deleted_at.is_(None))
        .first()
    )
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life plan not found.")
    return plan


def create_plan(db: Session, tenant_id: UUID, user_id: UUID, data: TlPlanCreate) -> TlPlan:
    plan = TlPlan(
        tenant_id=tenant_id,
        name=data.name.strip(),
        plan_code=data.plan_code.strip().upper(),
        status="draft",
        term_min_years=data.term_min_years,
        term_max_years=data.term_max_years,
        min_entry_age=data.min_entry_age,
        max_entry_age=data.max_entry_age,
        sum_assured_options=[float(x) for x in data.sum_assured_options],
        gst_percent=data.gst_percent,
        suicide_clause_months=data.suicide_clause_months,
        contestability_years=data.contestability_years,
        exclusions=data.exclusions,
        is_active=data.is_active,
    )
    db.add(plan)
    _flush_409(db, f"Term life plan code '{plan.plan_code}' already exists.")
    log_audit(db, tenant_id, user_id, "CREATE", "tl_plans", plan.id, f"Created term life plan {plan.plan_code}.")
    _commit_409(db, f"Term life plan code '{plan.plan_code}' already exists.")
    db.refresh(plan)
    return plan


def update_plan(db: Session, tenant_id: UUID, user_id: UUID, plan_id: UUID, data: TlPlanUpdate) -> TlPlan:
    plan = get_plan(db, tenant_id, plan_id)
    updates = data.model_dump(exclude_unset=True)
    if plan.status == "active" and any(k in RATING_RELEVANT_TL_FIELDS for k in updates):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rating-relevant fields cannot be modified on an active term life plan. Retire and clone instead.",
        )
    if "sum_assured_options" in updates and updates["sum_assured_options"] is not None:
        updates["sum_assured_options"] = [float(x) for x in updates["sum_assured_options"]]
    if "plan_code" in updates and updates["plan_code"] is not None:
        updates["plan_code"] = updates["plan_code"].strip().upper()
    for field, val in updates.items():
        setattr(plan, field, val)
    if plan.term_max_years < plan.term_min_years:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="term_max_years must be >= term_min_years.")
    if plan.max_entry_age < plan.min_entry_age:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="max_entry_age must be >= min_entry_age.")
    plan.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "tl_plans", plan.id, f"Updated term life plan {plan.plan_code}.")
    _commit_409(db, "Term life plan code conflicts with an existing plan.")
    db.refresh(plan)
    return plan


def activate_plan(db: Session, tenant_id: UUID, user_id: UUID, plan_id: UUID) -> TlPlan:
    plan = get_plan(db, tenant_id, plan_id)
    if plan.status == "retired":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Retired term life plan cannot be activated.")
    if plan.status == "active":
        return plan
    has_rate = (
        db.query(TlPlanRate.id)
        .filter(
            TlPlanRate.plan_id == plan.id,
            TlPlanRate.tenant_id == tenant_id,
            TlPlanRate.is_active.is_(True),
            TlPlanRate.deleted_at.is_(None),
        )
        .first()
        is not None
    )
    if not has_rate:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Term life plan requires at least one active rate row before activation.",
        )
    plan.status = "active"
    plan.is_active = True
    plan.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "tl_plans", plan.id, f"Activated term life plan {plan.plan_code}.")
    db.commit()
    db.refresh(plan)
    return plan


def retire_plan(db: Session, tenant_id: UUID, user_id: UUID, plan_id: UUID) -> TlPlan:
    plan = get_plan(db, tenant_id, plan_id)
    if plan.status == "retired":
        return plan
    plan.status = "retired"
    plan.is_active = False
    plan.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "tl_plans", plan.id, f"Retired term life plan {plan.plan_code}.")
    db.commit()
    db.refresh(plan)
    return plan


# ─── Plan Rates ─────────────────────────────────────────────────────────────
def _ensure_no_rate_overlap(
    db: Session,
    tenant_id: UUID,
    *,
    plan_id: UUID,
    age_min: int,
    age_max: int,
    gender: str,
    is_smoker: bool,
    term_years: int,
    sum_assured: Decimal,
    exclude_rate_id: UUID | None = None,
) -> None:
    q = db.query(TlPlanRate).filter(
        TlPlanRate.tenant_id == tenant_id,
        TlPlanRate.plan_id == plan_id,
        TlPlanRate.gender == gender,
        TlPlanRate.is_smoker.is_(is_smoker),
        TlPlanRate.term_years == term_years,
        TlPlanRate.sum_assured == sum_assured,
        TlPlanRate.deleted_at.is_(None),
        TlPlanRate.age_min <= age_max,
        TlPlanRate.age_max >= age_min,
    )
    if exclude_rate_id is not None:
        q = q.filter(TlPlanRate.id != exclude_rate_id)
    if q.first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Overlapping age band exists for this plan, gender, smoker status, term, and sum assured.",
        )


def list_rates(
    db: Session,
    tenant_id: UUID,
    *,
    plan_id: UUID | None = None,
    gender: str | None = None,
    is_smoker: bool | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(TlPlanRate).filter(TlPlanRate.tenant_id == tenant_id, TlPlanRate.deleted_at.is_(None))
    if plan_id:
        q = q.filter(TlPlanRate.plan_id == plan_id)
    if gender:
        q = q.filter(TlPlanRate.gender == gender)
    if is_smoker is not None:
        q = q.filter(TlPlanRate.is_smoker.is_(is_smoker))
    return _paginate(q.order_by(TlPlanRate.age_min.asc()), page, page_size)


def create_rate(db: Session, tenant_id: UUID, user_id: UUID, data: TlPlanRateCreate) -> TlPlanRate:
    get_plan(db, tenant_id, data.plan_id)
    _ensure_no_rate_overlap(
        db,
        tenant_id,
        plan_id=data.plan_id,
        age_min=data.age_min,
        age_max=data.age_max,
        gender=data.gender,
        is_smoker=data.is_smoker,
        term_years=data.term_years,
        sum_assured=data.sum_assured,
    )
    rate = TlPlanRate(tenant_id=tenant_id, **data.model_dump())
    db.add(rate)
    _flush_409(db, "Duplicate term life rate entry.")
    log_audit(db, tenant_id, user_id, "CREATE", "tl_plan_rates", rate.id, "Created term life plan rate.")
    _commit_409(db, "Duplicate term life rate entry.")
    db.refresh(rate)
    return rate


def update_rate(db: Session, tenant_id: UUID, user_id: UUID, rate_id: UUID, data: TlPlanRateUpdate) -> TlPlanRate:
    rate = (
        db.query(TlPlanRate)
        .filter(TlPlanRate.id == rate_id, TlPlanRate.tenant_id == tenant_id, TlPlanRate.deleted_at.is_(None))
        .first()
    )
    if not rate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life plan rate not found.")
    updates = data.model_dump(exclude_unset=True)
    new_age_min = updates.get("age_min", rate.age_min)
    new_age_max = updates.get("age_max", rate.age_max)
    if new_age_max < new_age_min:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="age_max must be >= age_min.")
    _ensure_no_rate_overlap(
        db,
        tenant_id,
        plan_id=rate.plan_id,
        age_min=new_age_min,
        age_max=new_age_max,
        gender=updates.get("gender", rate.gender),
        is_smoker=updates.get("is_smoker", rate.is_smoker),
        term_years=updates.get("term_years", rate.term_years),
        sum_assured=updates.get("sum_assured", rate.sum_assured),
        exclude_rate_id=rate.id,
    )
    for k, v in updates.items():
        setattr(rate, k, v)
    rate.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "tl_plan_rates", rate.id, "Updated term life plan rate.")
    _commit_409(db, "Term life rate conflicts with an existing rate.")
    db.refresh(rate)
    return rate


def delete_rate(db: Session, tenant_id: UUID, user_id: UUID, rate_id: UUID) -> None:
    rate = (
        db.query(TlPlanRate)
        .filter(TlPlanRate.id == rate_id, TlPlanRate.tenant_id == tenant_id, TlPlanRate.deleted_at.is_(None))
        .first()
    )
    if not rate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life plan rate not found.")
    soft_delete_record(rate, user_id)
    log_audit(db, tenant_id, user_id, "DELETE", "tl_plan_rates", rate.id, "Soft-deleted term life plan rate.")
    db.commit()


# ─── Plan Riders ────────────────────────────────────────────────────────────
def list_riders(
    db: Session,
    tenant_id: UUID,
    *,
    plan_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(TlPlanRider).filter(TlPlanRider.tenant_id == tenant_id, TlPlanRider.deleted_at.is_(None))
    if plan_id:
        q = q.filter(TlPlanRider.plan_id == plan_id)
    return _paginate(q.order_by(TlPlanRider.rider_code.asc()), page, page_size)


def create_rider(db: Session, tenant_id: UUID, user_id: UUID, data: TlPlanRiderCreate) -> TlPlanRider:
    get_plan(db, tenant_id, data.plan_id)
    rider = TlPlanRider(tenant_id=tenant_id, **data.model_dump())
    db.add(rider)
    _flush_409(db, f"Rider '{data.rider_code}' already exists for this plan.")
    log_audit(db, tenant_id, user_id, "CREATE", "tl_plan_riders", rider.id, f"Created term life rider {rider.rider_code}.")
    _commit_409(db, f"Rider '{data.rider_code}' already exists for this plan.")
    db.refresh(rider)
    return rider


def update_rider(
    db: Session, tenant_id: UUID, user_id: UUID, rider_id: UUID, data: TlPlanRiderUpdate
) -> TlPlanRider:
    rider = (
        db.query(TlPlanRider)
        .filter(TlPlanRider.id == rider_id, TlPlanRider.tenant_id == tenant_id, TlPlanRider.deleted_at.is_(None))
        .first()
    )
    if not rider:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life rider not found.")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(rider, k, v)
    rider.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "tl_plan_riders", rider.id, f"Updated term life rider {rider.rider_code}.")
    _commit_409(db, "Term life rider conflicts with an existing rider.")
    db.refresh(rider)
    return rider


def delete_rider(db: Session, tenant_id: UUID, user_id: UUID, rider_id: UUID) -> None:
    rider = (
        db.query(TlPlanRider)
        .filter(TlPlanRider.id == rider_id, TlPlanRider.tenant_id == tenant_id, TlPlanRider.deleted_at.is_(None))
        .first()
    )
    if not rider:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Term life rider not found.")
    soft_delete_record(rider, user_id)
    log_audit(db, tenant_id, user_id, "DELETE", "tl_plan_riders", rider.id, f"Soft-deleted term life rider {rider.rider_code}.")
    db.commit()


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
    """Paginated list of customers/policies enrolled in a Term Life plan (safe fields only)."""
    from app.models.insurance import InsCustomer
    from app.models.term_life import TlPolicy

    get_plan(db, tenant_id, plan_id)

    q = (
        db.query(TlPolicy, InsCustomer)
        .join(InsCustomer, InsCustomer.id == TlPolicy.customer_id)
        .filter(
            TlPolicy.tenant_id == tenant_id,
            TlPolicy.plan_id == plan_id,
            TlPolicy.deleted_at.is_(None),
            InsCustomer.tenant_id == tenant_id,
            InsCustomer.deleted_at.is_(None),
        )
    )
    if status_filter:
        q = q.filter(TlPolicy.status == status_filter)
    if agency_id:
        q = q.filter(TlPolicy.agency_id == agency_id)
    if search and search.strip():
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                InsCustomer.full_name.ilike(term),
                TlPolicy.policy_number.ilike(term),
            )
        )

    total = q.count()
    rows = q.order_by(TlPolicy.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
    pages = max(1, math.ceil(total / page_size)) if total else 1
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
            "sum_assured": pol.sum_assured,
            "annual_premium": pol.annual_premium,
            "start_date": pol.start_date,
            "end_date": pol.end_date,
        }
        for pol, cust in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages}
