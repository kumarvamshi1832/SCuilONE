"""Business rules & CRUD services for Personal Accident (PA) catalog (Plans, Rates, Plan Customers)."""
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
from app.models.personal_accident import PaPlan, PaPlanRate
from app.schemas.personal_accident import PaPlanCreate, PaPlanRateCreate, PaPlanRateUpdate, PaPlanUpdate
from app.services.audit_service import log_audit

RATING_RELEVANT_PA_FIELDS = {
    "plan_code",
    "min_entry_age",
    "max_entry_age",
    "sum_insured_options",
    "gst_percent",
    "ptd_payout_percent",
    "ttd_weekly_percent",
    "ttd_max_weeks",
    "ppd_schedule",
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
    q = db.query(PaPlan).filter(PaPlan.tenant_id == tenant_id, PaPlan.deleted_at.is_(None))
    if status_filter:
        q = q.filter(PaPlan.status == status_filter)
    if is_active is not None:
        q = q.filter(PaPlan.is_active.is_(is_active))
    if search and search.strip():
        term = f"%{search.strip()}%"
        q = q.filter(or_(PaPlan.name.ilike(term), PaPlan.plan_code.ilike(term)))
    return _paginate(q.order_by(PaPlan.created_at.desc()), page, page_size)


def get_plan(db: Session, tenant_id: UUID, plan_id: UUID) -> PaPlan:
    plan = (
        db.query(PaPlan)
        .filter(PaPlan.id == plan_id, PaPlan.tenant_id == tenant_id, PaPlan.deleted_at.is_(None))
        .first()
    )
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA plan not found.")
    return plan


def create_plan(db: Session, tenant_id: UUID, user_id: UUID, data: PaPlanCreate) -> PaPlan:
    plan = PaPlan(
        tenant_id=tenant_id,
        name=data.name.strip(),
        plan_code=data.plan_code.strip().upper(),
        status="draft",
        min_entry_age=data.min_entry_age,
        max_entry_age=data.max_entry_age,
        sum_insured_options=[float(x) for x in data.sum_insured_options],
        gst_percent=data.gst_percent,
        ptd_payout_percent=data.ptd_payout_percent,
        ttd_weekly_percent=data.ttd_weekly_percent,
        ttd_max_weeks=data.ttd_max_weeks,
        ppd_schedule={k: float(v) for k, v in (data.ppd_schedule or {}).items()},
        exclusions=data.exclusions,
        is_active=data.is_active,
    )
    db.add(plan)
    _flush_409(db, f"PA plan code '{plan.plan_code}' already exists.")
    log_audit(db, tenant_id, user_id, "CREATE", "pa_plans", plan.id, f"Created PA plan {plan.plan_code}.")
    _commit_409(db, f"PA plan code '{plan.plan_code}' already exists.")
    db.refresh(plan)
    return plan


def update_plan(db: Session, tenant_id: UUID, user_id: UUID, plan_id: UUID, data: PaPlanUpdate) -> PaPlan:
    plan = get_plan(db, tenant_id, plan_id)
    updates = data.model_dump(exclude_unset=True)
    if plan.status == "active" and any(k in RATING_RELEVANT_PA_FIELDS for k in updates):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Rating-relevant fields cannot be modified on an active PA plan. Retire and clone instead.",
        )
    if "sum_insured_options" in updates and updates["sum_insured_options"] is not None:
        updates["sum_insured_options"] = [float(x) for x in updates["sum_insured_options"]]
    if "ppd_schedule" in updates and updates["ppd_schedule"] is not None:
        updates["ppd_schedule"] = {k: float(v) for k, v in updates["ppd_schedule"].items()}
    if "plan_code" in updates and updates["plan_code"] is not None:
        updates["plan_code"] = updates["plan_code"].strip().upper()
    for field, val in updates.items():
        setattr(plan, field, val)
    if plan.max_entry_age < plan.min_entry_age:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="max_entry_age must be >= min_entry_age.")
    plan.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_plans", plan.id, f"Updated PA plan {plan.plan_code}.")
    _commit_409(db, "PA plan code conflicts with an existing plan.")
    db.refresh(plan)
    return plan


def activate_plan(db: Session, tenant_id: UUID, user_id: UUID, plan_id: UUID) -> PaPlan:
    plan = get_plan(db, tenant_id, plan_id)
    if plan.status == "retired":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Retired PA plan cannot be activated.")
    if plan.status == "active":
        return plan
    has_rate = (
        db.query(PaPlanRate.id)
        .filter(
            PaPlanRate.plan_id == plan.id,
            PaPlanRate.tenant_id == tenant_id,
            PaPlanRate.is_active.is_(True),
            PaPlanRate.deleted_at.is_(None),
        )
        .first()
        is not None
    )
    if not has_rate:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="PA plan requires at least one active rate row before activation.",
        )
    plan.status = "active"
    plan.is_active = True
    plan.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_plans", plan.id, f"Activated PA plan {plan.plan_code}.")
    db.commit()
    db.refresh(plan)
    return plan


def retire_plan(db: Session, tenant_id: UUID, user_id: UUID, plan_id: UUID) -> PaPlan:
    plan = get_plan(db, tenant_id, plan_id)
    if plan.status == "retired":
        return plan
    plan.status = "retired"
    plan.is_active = False
    plan.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_plans", plan.id, f"Retired PA plan {plan.plan_code}.")
    db.commit()
    db.refresh(plan)
    return plan


# ─── Plan Rates ─────────────────────────────────────────────────────────────
def _ensure_no_rate_overlap(
    db: Session,
    tenant_id: UUID,
    *,
    plan_id: UUID,
    occupation_class: str,
    age_min: int,
    age_max: int,
    sum_insured: Decimal,
    exclude_rate_id: UUID | None = None,
) -> None:
    q = db.query(PaPlanRate).filter(
        PaPlanRate.tenant_id == tenant_id,
        PaPlanRate.plan_id == plan_id,
        PaPlanRate.occupation_class == occupation_class,
        PaPlanRate.sum_insured == sum_insured,
        PaPlanRate.deleted_at.is_(None),
        PaPlanRate.age_min <= age_max,
        PaPlanRate.age_max >= age_min,
    )
    if exclude_rate_id is not None:
        q = q.filter(PaPlanRate.id != exclude_rate_id)
    if q.first() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Overlapping age band exists for this PA plan, occupation class, and sum insured.",
        )


def list_rates(
    db: Session,
    tenant_id: UUID,
    *,
    plan_id: UUID | None = None,
    occupation_class: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(PaPlanRate).filter(PaPlanRate.tenant_id == tenant_id, PaPlanRate.deleted_at.is_(None))
    if plan_id:
        q = q.filter(PaPlanRate.plan_id == plan_id)
    if occupation_class:
        q = q.filter(PaPlanRate.occupation_class == occupation_class)
    return _paginate(q.order_by(PaPlanRate.age_min.asc()), page, page_size)


def create_rate(db: Session, tenant_id: UUID, user_id: UUID, data: PaPlanRateCreate) -> PaPlanRate:
    get_plan(db, tenant_id, data.plan_id)
    _ensure_no_rate_overlap(
        db,
        tenant_id,
        plan_id=data.plan_id,
        occupation_class=data.occupation_class,
        age_min=data.age_min,
        age_max=data.age_max,
        sum_insured=data.sum_insured,
    )
    rate = PaPlanRate(tenant_id=tenant_id, **data.model_dump())
    db.add(rate)
    _flush_409(db, "Duplicate PA plan rate entry.")
    log_audit(db, tenant_id, user_id, "CREATE", "pa_plan_rates", rate.id, "Created PA plan rate.")
    _commit_409(db, "Duplicate PA plan rate entry.")
    db.refresh(rate)
    return rate


def update_rate(db: Session, tenant_id: UUID, user_id: UUID, rate_id: UUID, data: PaPlanRateUpdate) -> PaPlanRate:
    rate = (
        db.query(PaPlanRate)
        .filter(PaPlanRate.id == rate_id, PaPlanRate.tenant_id == tenant_id, PaPlanRate.deleted_at.is_(None))
        .first()
    )
    if not rate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA plan rate not found.")
    updates = data.model_dump(exclude_unset=True)
    new_age_min = updates.get("age_min", rate.age_min)
    new_age_max = updates.get("age_max", rate.age_max)
    if new_age_max < new_age_min:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="age_max must be >= age_min.")
    _ensure_no_rate_overlap(
        db,
        tenant_id,
        plan_id=rate.plan_id,
        occupation_class=updates.get("occupation_class", rate.occupation_class),
        age_min=new_age_min,
        age_max=new_age_max,
        sum_insured=updates.get("sum_insured", rate.sum_insured),
        exclude_rate_id=rate.id,
    )
    for k, v in updates.items():
        setattr(rate, k, v)
    rate.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "pa_plan_rates", rate.id, "Updated PA plan rate.")
    _commit_409(db, "PA rate conflicts with an existing rate.")
    db.refresh(rate)
    return rate


def delete_rate(db: Session, tenant_id: UUID, user_id: UUID, rate_id: UUID) -> None:
    rate = (
        db.query(PaPlanRate)
        .filter(PaPlanRate.id == rate_id, PaPlanRate.tenant_id == tenant_id, PaPlanRate.deleted_at.is_(None))
        .first()
    )
    if not rate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="PA plan rate not found.")
    soft_delete_record(rate, user_id)
    log_audit(db, tenant_id, user_id, "DELETE", "pa_plan_rates", rate.id, "Soft-deleted PA plan rate.")
    db.commit()


# ─── Plan Customers List ────────────────────────────────────────────────────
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
    """Paginated list of customers/policies enrolled in a PA plan (safe fields only)."""
    from app.models.insurance import InsCustomer
    from app.models.personal_accident import PaPolicy

    get_plan(db, tenant_id, plan_id)
    q = (
        db.query(PaPolicy, InsCustomer)
        .join(InsCustomer, InsCustomer.id == PaPolicy.customer_id)
        .filter(
            PaPolicy.tenant_id == tenant_id,
            PaPolicy.plan_id == plan_id,
            PaPolicy.deleted_at.is_(None),
            InsCustomer.tenant_id == tenant_id,
            InsCustomer.deleted_at.is_(None),
        )
    )
    if status_filter:
        q = q.filter(PaPolicy.status == status_filter)
    if agency_id:
        q = q.filter(PaPolicy.agency_id == agency_id)
    if search and search.strip():
        term = f"%{search.strip()}%"
        q = q.filter(or_(InsCustomer.full_name.ilike(term), PaPolicy.policy_number.ilike(term)))

    total = q.count()
    rows = q.order_by(PaPolicy.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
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
            "occupation_class": pol.occupation_class,
            "sum_insured": pol.sum_insured,
            "annual_premium": pol.annual_premium,
            "start_date": pol.start_date,
            "end_date": pol.end_date,
        }
        for pol, cust in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages}
