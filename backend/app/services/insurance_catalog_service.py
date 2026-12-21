"""Business rules & CRUD services for Health Insurance catalog (Checkpoint 2A)."""
from __future__ import annotations

import math
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.agency import CompanyAgencyConnection
from app.models.insurance import (
    InsAgencyPlanCommission,
    InsHospitalNetwork,
    InsInsurerProfile,
    InsLead,
    InsPlan,
    InsPlanRider,
    InsPremiumRate,
)
from app.models.mixins import soft_delete_record
from app.schemas.insurance_catalog import (
    InsCommissionCreate,
    InsCommissionUpdate,
    InsHospitalCreate,
    InsHospitalUpdate,
    InsPlanCreate,
    InsPlanRiderCreate,
    InsPlanRiderUpdate,
    InsPlanUpdate,
    InsPremiumRateCreate,
    InsPremiumRateUpdate,
    InsurerProfileUpsert,
)
from app.services.audit_service import log_audit

RATING_RELEVANT_PLAN_FIELDS = {
    "plan_code",
    "plan_type",
    "min_entry_age",
    "max_entry_age",
    "sum_insured_options",
    "tenure_options",
    "initial_waiting_days",
    "ped_waiting_months",
    "specific_disease_waiting_months",
    "copay_percent",
    "copay_from_age",
    "room_rent_cap_percent",
    "icu_cap_percent",
    "proportionate_deduction",
    "proportionate_categories",
    "floater_discount_percent",
    "gst_percent",
    "sub_limits",
}


def _paginate(query, page: int, page_size: int) -> dict:
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    pages = max(1, math.ceil(total / page_size)) if total > 0 else 1
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
    }


def _flush_with_conflict_guard(db: Session, detail: str) -> None:
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _commit_with_conflict_guard(db: Session, detail: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)


def _get_plan_or_404(db: Session, tenant_id: UUID, plan_id: UUID) -> InsPlan:
    plan = db.query(InsPlan).filter(InsPlan.id == plan_id, InsPlan.tenant_id == tenant_id).first()
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance plan not found.")
    return plan


def get_plan(db: Session, tenant_id: UUID, plan_id: UUID) -> InsPlan:
    return _get_plan_or_404(db, tenant_id, plan_id)


# ─── Insurer Profile ────────────────────────────────────────────────────────
def get_insurer_profile(db: Session, tenant_id: UUID) -> InsInsurerProfile:
    profile = db.query(InsInsurerProfile).filter(InsInsurerProfile.tenant_id == tenant_id).first()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurer profile not configured.")
    return profile


def upsert_insurer_profile(
    db: Session, tenant_id: UUID, user_id: UUID, data: InsurerProfileUpsert
) -> InsInsurerProfile:
    profile = db.query(InsInsurerProfile).filter(InsInsurerProfile.tenant_id == tenant_id).first()
    payload = data.model_dump()
    if profile is None:
        profile = InsInsurerProfile(tenant_id=tenant_id, **payload)
        db.add(profile)
        _flush_with_conflict_guard(db, "Insurer profile already exists for this tenant.")
        log_audit(db, tenant_id, user_id, "CREATE", "ins_insurer_profiles", profile.id, "Created insurer profile.")
    else:
        for field, val in payload.items():
            setattr(profile, field, val)
        profile.updated_at = utcnow_naive()
        log_audit(db, tenant_id, user_id, "UPDATE", "ins_insurer_profiles", profile.id, "Updated insurer profile.")
    _commit_with_conflict_guard(db, "Insurer profile already exists for this tenant.")
    db.refresh(profile)
    return profile


# ─── Plans ──────────────────────────────────────────────────────────────────
def list_plans(
    db: Session,
    tenant_id: UUID,
    *,
    search: str | None = None,
    plan_type: str | None = None,
    plan_status: str | None = None,
    is_active: bool | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(InsPlan).filter(InsPlan.tenant_id == tenant_id)
    if plan_type:
        q = q.filter(InsPlan.plan_type == plan_type)
    if plan_status:
        q = q.filter(InsPlan.status == plan_status)
    if is_active is not None:
        q = q.filter(InsPlan.is_active.is_(is_active))
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(or_(InsPlan.name.ilike(term), InsPlan.plan_code.ilike(term)))
    return _paginate(q.order_by(InsPlan.created_at.desc()), page, page_size)


def create_plan(db: Session, tenant_id: UUID, user_id: UUID, data: InsPlanCreate) -> InsPlan:
    payload = data.model_dump()
    payload["sum_insured_options"] = [float(v) for v in payload["sum_insured_options"]]
    plan = InsPlan(tenant_id=tenant_id, status="draft", **payload)
    db.add(plan)
    _flush_with_conflict_guard(db, f"Plan code '{data.plan_code}' already exists.")
    log_audit(db, tenant_id, user_id, "CREATE", "ins_plans", plan.id, f"Created plan {plan.plan_code}.")
    _commit_with_conflict_guard(db, f"Plan code '{data.plan_code}' already exists.")
    db.refresh(plan)
    return plan


def update_plan(db: Session, tenant_id: UUID, user_id: UUID, plan_id: UUID, data: InsPlanUpdate) -> InsPlan:
    plan = _get_plan_or_404(db, tenant_id, plan_id)
    changes = data.model_dump(exclude_unset=True)
    if plan.status == "active":
        blocked = sorted(k for k in changes if k in RATING_RELEVANT_PLAN_FIELDS)
        if blocked:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Active plans cannot modify rating-relevant fields "
                    f"({', '.join(blocked)}); retire the plan and create a new version."
                ),
            )
    if "sum_insured_options" in changes and changes["sum_insured_options"] is not None:
        changes["sum_insured_options"] = [float(v) for v in changes["sum_insured_options"]]

    new_min = changes.get("min_entry_age", plan.min_entry_age)
    new_max = changes.get("max_entry_age", plan.max_entry_age)
    if new_min > new_max:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="min_entry_age must be <= max_entry_age.")

    for field, val in changes.items():
        setattr(plan, field, val)
    plan.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "ins_plans", plan.id, f"Updated plan {plan.plan_code}.")
    _commit_with_conflict_guard(db, "Plan code conflicts with an existing plan.")
    db.refresh(plan)
    return plan


def activate_plan(db: Session, tenant_id: UUID, user_id: UUID, plan_id: UUID) -> InsPlan:
    plan = _get_plan_or_404(db, tenant_id, plan_id)
    if plan.status == "retired":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Retired plans cannot be activated; clone a new draft.")
    if not plan.sum_insured_options or len(plan.sum_insured_options) == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Plan must have at least one sum_insured_options entry before activation.",
        )
    rate_count = (
        db.query(InsPremiumRate.id)
        .filter(
            InsPremiumRate.tenant_id == tenant_id,
            InsPremiumRate.plan_id == plan.id,
            InsPremiumRate.is_active.is_(True),
        )
        .count()
    )
    if rate_count == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Plan must have at least one active premium rate before activation.",
        )
    plan.status = "active"
    plan.is_active = True
    plan.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "ACTIVATE", "ins_plans", plan.id, f"Activated plan {plan.plan_code}.")
    db.commit()
    db.refresh(plan)
    return plan


def retire_plan(db: Session, tenant_id: UUID, user_id: UUID, plan_id: UUID) -> InsPlan:
    plan = _get_plan_or_404(db, tenant_id, plan_id)
    if plan.status == "draft":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Draft plans cannot be retired directly; delete instead.")
    plan.status = "retired"
    plan.is_active = False
    plan.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "RETIRE", "ins_plans", plan.id, f"Retired plan {plan.plan_code}.")
    db.commit()
    db.refresh(plan)
    return plan


def delete_plan(db: Session, tenant_id: UUID, user_id: UUID, plan_id: UUID) -> None:
    plan = _get_plan_or_404(db, tenant_id, plan_id)
    referenced = (
        db.query(InsLead.id)
        .filter(InsLead.tenant_id == tenant_id, InsLead.interested_plan_id == plan.id)
        .first()
    )
    if referenced:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Plan is referenced by existing leads and can be retired but not deleted.",
        )
    soft_delete_record(plan, user_id)
    log_audit(db, tenant_id, user_id, "DELETE", "ins_plans", plan.id, f"Soft-deleted plan {plan.plan_code}.")
    db.commit()


# ─── Riders ─────────────────────────────────────────────────────────────────
def list_riders(
    db: Session,
    tenant_id: UUID,
    *,
    plan_id: UUID | None = None,
    is_active: bool | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(InsPlanRider).filter(InsPlanRider.tenant_id == tenant_id)
    if plan_id:
        q = q.filter(InsPlanRider.plan_id == plan_id)
    if is_active is not None:
        q = q.filter(InsPlanRider.is_active.is_(is_active))
    if search:
        q = q.filter(InsPlanRider.name.ilike(f"%{search.strip()}%"))
    return _paginate(q.order_by(InsPlanRider.created_at.desc()), page, page_size)


def create_rider(db: Session, tenant_id: UUID, user_id: UUID, data: InsPlanRiderCreate) -> InsPlanRider:
    _get_plan_or_404(db, tenant_id, data.plan_id)
    rider = InsPlanRider(tenant_id=tenant_id, **data.model_dump())
    db.add(rider)
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "ins_plan_riders", rider.id, f"Created rider {rider.name}.")
    db.commit()
    db.refresh(rider)
    return rider


def update_rider(db: Session, tenant_id: UUID, user_id: UUID, rider_id: UUID, data: InsPlanRiderUpdate) -> InsPlanRider:
    rider = db.query(InsPlanRider).filter(InsPlanRider.id == rider_id, InsPlanRider.tenant_id == tenant_id).first()
    if not rider:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan rider not found.")
    changes = data.model_dump(exclude_unset=True)
    p_type = changes.get("premium_type", rider.premium_type)
    p_val = changes.get("premium_value", rider.premium_value)
    if p_type == "percent" and Decimal(p_val) > Decimal("100"):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Percentage rider premium_value must be <= 100.")
    min_a = changes.get("min_age", rider.min_age)
    max_a = changes.get("max_age", rider.max_age)
    if min_a is not None and max_a is not None and min_a > max_a:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="min_age must be <= max_age.")
    for field, val in changes.items():
        setattr(rider, field, val)
    rider.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "ins_plan_riders", rider.id, f"Updated rider {rider.name}.")
    db.commit()
    db.refresh(rider)
    return rider


def delete_rider(db: Session, tenant_id: UUID, user_id: UUID, rider_id: UUID) -> None:
    rider = db.query(InsPlanRider).filter(InsPlanRider.id == rider_id, InsPlanRider.tenant_id == tenant_id).first()
    if not rider:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan rider not found.")
    soft_delete_record(rider, user_id)
    log_audit(db, tenant_id, user_id, "DELETE", "ins_plan_riders", rider.id, f"Soft-deleted rider {rider.name}.")
    db.commit()


# ─── Premium Rates ──────────────────────────────────────────────────────────
def _ensure_no_rate_overlap(
    db: Session,
    *,
    tenant_id: UUID,
    plan_id: UUID,
    city_tier: int,
    sum_insured: Decimal,
    tenure_years: int,
    age_min: int,
    age_max: int,
    exclude_rate_id: UUID | None = None,
) -> None:
    q = db.query(InsPremiumRate).filter(
        InsPremiumRate.tenant_id == tenant_id,
        InsPremiumRate.plan_id == plan_id,
        InsPremiumRate.city_tier == city_tier,
        InsPremiumRate.sum_insured == sum_insured,
        InsPremiumRate.tenure_years == tenure_years,
        InsPremiumRate.age_min <= age_max,
        InsPremiumRate.age_max >= age_min,
    )
    if exclude_rate_id is not None:
        q = q.filter(InsPremiumRate.id != exclude_rate_id)
    conflict = q.first()
    if conflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Overlapping age band ({conflict.age_min}-{conflict.age_max}) already exists "
                f"for tier {city_tier}, sum insured {sum_insured}, tenure {tenure_years}y."
            ),
        )


def list_rates(
    db: Session,
    tenant_id: UUID,
    *,
    plan_id: UUID | None = None,
    city_tier: int | None = None,
    is_active: bool | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(InsPremiumRate).filter(InsPremiumRate.tenant_id == tenant_id)
    if plan_id:
        q = q.filter(InsPremiumRate.plan_id == plan_id)
    if city_tier is not None:
        q = q.filter(InsPremiumRate.city_tier == city_tier)
    if is_active is not None:
        q = q.filter(InsPremiumRate.is_active.is_(is_active))
    return _paginate(
        q.order_by(InsPremiumRate.plan_id, InsPremiumRate.city_tier, InsPremiumRate.age_min),
        page,
        page_size,
    )


def create_rate(db: Session, tenant_id: UUID, user_id: UUID, data: InsPremiumRateCreate) -> InsPremiumRate:
    _get_plan_or_404(db, tenant_id, data.plan_id)
    _ensure_no_rate_overlap(
        db,
        tenant_id=tenant_id,
        plan_id=data.plan_id,
        city_tier=data.city_tier,
        sum_insured=data.sum_insured,
        tenure_years=data.tenure_years,
        age_min=data.age_min,
        age_max=data.age_max,
    )
    rate = InsPremiumRate(tenant_id=tenant_id, **data.model_dump())
    db.add(rate)
    _flush_with_conflict_guard(db, "Duplicate premium rate for this natural key.")
    log_audit(db, tenant_id, user_id, "CREATE", "ins_premium_rates", rate.id, f"Created rate {rate.age_min}-{rate.age_max}.")
    _commit_with_conflict_guard(db, "Duplicate premium rate for this natural key.")
    db.refresh(rate)
    return rate


def update_rate(db: Session, tenant_id: UUID, user_id: UUID, rate_id: UUID, data: InsPremiumRateUpdate) -> InsPremiumRate:
    rate = db.query(InsPremiumRate).filter(InsPremiumRate.id == rate_id, InsPremiumRate.tenant_id == tenant_id).first()
    if not rate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Premium rate not found.")
    changes = data.model_dump(exclude_unset=True)
    age_min = changes.get("age_min", rate.age_min)
    age_max = changes.get("age_max", rate.age_max)
    if age_min > age_max:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="age_min must be <= age_max.")
    city_tier = changes.get("city_tier", rate.city_tier)
    sum_insured = changes.get("sum_insured", rate.sum_insured)
    tenure_years = changes.get("tenure_years", rate.tenure_years)
    _ensure_no_rate_overlap(
        db,
        tenant_id=tenant_id,
        plan_id=rate.plan_id,
        city_tier=city_tier,
        sum_insured=sum_insured,
        tenure_years=tenure_years,
        age_min=age_min,
        age_max=age_max,
        exclude_rate_id=rate.id,
    )
    for field, val in changes.items():
        setattr(rate, field, val)
    rate.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "ins_premium_rates", rate.id, f"Updated rate {rate.age_min}-{rate.age_max}.")
    _commit_with_conflict_guard(db, "Duplicate premium rate for this natural key.")
    db.refresh(rate)
    return rate


def delete_rate(db: Session, tenant_id: UUID, user_id: UUID, rate_id: UUID) -> None:
    rate = db.query(InsPremiumRate).filter(InsPremiumRate.id == rate_id, InsPremiumRate.tenant_id == tenant_id).first()
    if not rate:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Premium rate not found.")
    soft_delete_record(rate, user_id)
    log_audit(db, tenant_id, user_id, "DELETE", "ins_premium_rates", rate.id, "Soft-deleted premium rate.")
    db.commit()


# ─── Hospital Network ───────────────────────────────────────────────────────
def list_hospitals(
    db: Session,
    tenant_id: UUID,
    *,
    city: str | None = None,
    state: str | None = None,
    is_cashless: bool | None = None,
    is_active: bool | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(InsHospitalNetwork).filter(InsHospitalNetwork.tenant_id == tenant_id)
    if city:
        q = q.filter(InsHospitalNetwork.city.ilike(city.strip()))
    if state:
        q = q.filter(InsHospitalNetwork.state.ilike(state.strip()))
    if is_cashless is not None:
        q = q.filter(InsHospitalNetwork.is_cashless.is_(is_cashless))
    if is_active is not None:
        q = q.filter(InsHospitalNetwork.is_active.is_(is_active))
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                InsHospitalNetwork.name.ilike(term),
                InsHospitalNetwork.hospital_code.ilike(term),
                InsHospitalNetwork.city.ilike(term),
            )
        )
    return _paginate(q.order_by(InsHospitalNetwork.name.asc()), page, page_size)


def create_hospital(db: Session, tenant_id: UUID, user_id: UUID, data: InsHospitalCreate) -> InsHospitalNetwork:
    hosp = InsHospitalNetwork(tenant_id=tenant_id, **data.model_dump())
    db.add(hosp)
    _flush_with_conflict_guard(db, f"Hospital code '{data.hospital_code}' already exists.")
    log_audit(db, tenant_id, user_id, "CREATE", "ins_hospital_network", hosp.id, f"Added hospital {hosp.hospital_code}.")
    _commit_with_conflict_guard(db, f"Hospital code '{data.hospital_code}' already exists.")
    db.refresh(hosp)
    return hosp


def update_hospital(
    db: Session, tenant_id: UUID, user_id: UUID, hospital_id: UUID, data: InsHospitalUpdate
) -> InsHospitalNetwork:
    hosp = (
        db.query(InsHospitalNetwork)
        .filter(InsHospitalNetwork.id == hospital_id, InsHospitalNetwork.tenant_id == tenant_id)
        .first()
    )
    if not hosp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found.")
    for field, val in data.model_dump(exclude_unset=True).items():
        setattr(hosp, field, val)
    hosp.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "ins_hospital_network", hosp.id, f"Updated hospital {hosp.hospital_code}.")
    _commit_with_conflict_guard(db, "Hospital code conflicts with an existing hospital.")
    db.refresh(hosp)
    return hosp


def delete_hospital(db: Session, tenant_id: UUID, user_id: UUID, hospital_id: UUID) -> None:
    hosp = (
        db.query(InsHospitalNetwork)
        .filter(InsHospitalNetwork.id == hospital_id, InsHospitalNetwork.tenant_id == tenant_id)
        .first()
    )
    if not hosp:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Hospital not found.")
    soft_delete_record(hosp, user_id)
    log_audit(db, tenant_id, user_id, "DELETE", "ins_hospital_network", hosp.id, f"Soft-deleted hospital {hosp.hospital_code}.")
    db.commit()


# ─── Agency Plan Commissions ────────────────────────────────────────────────
def list_commissions(
    db: Session,
    tenant_id: UUID,
    *,
    company_agency_connection_id: UUID | None = None,
    plan_id: UUID | None = None,
    is_active: bool | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(InsAgencyPlanCommission).filter(InsAgencyPlanCommission.tenant_id == tenant_id)
    if company_agency_connection_id:
        q = q.filter(InsAgencyPlanCommission.company_agency_connection_id == company_agency_connection_id)
    if plan_id:
        q = q.filter(InsAgencyPlanCommission.plan_id == plan_id)
    if is_active is not None:
        q = q.filter(InsAgencyPlanCommission.is_active.is_(is_active))
    return _paginate(q.order_by(InsAgencyPlanCommission.effective_from.desc()), page, page_size)


def create_commission(db: Session, tenant_id: UUID, user_id: UUID, data: InsCommissionCreate) -> InsAgencyPlanCommission:
    conn = (
        db.query(CompanyAgencyConnection)
        .filter(
            CompanyAgencyConnection.id == data.company_agency_connection_id,
            CompanyAgencyConnection.company_tenant_id == tenant_id,
        )
        .first()
    )
    if not conn:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Company-agency connection not found.")
    if conn.status != "Active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Commissions can only be configured for an Active company-agency connection.",
        )
    _get_plan_or_404(db, tenant_id, data.plan_id)

    comm = InsAgencyPlanCommission(tenant_id=tenant_id, **data.model_dump())
    db.add(comm)
    _flush_with_conflict_guard(db, "Commission already exists for this agency connection, plan, and effective_from.")
    log_audit(
        db,
        tenant_id,
        user_id,
        "CREATE",
        "ins_agency_plan_commissions",
        comm.id,
        f"Created commission for plan {data.plan_id}.",
    )
    _commit_with_conflict_guard(db, "Commission already exists for this agency connection, plan, and effective_from.")
    db.refresh(comm)
    return comm


def update_commission(
    db: Session, tenant_id: UUID, user_id: UUID, commission_id: UUID, data: InsCommissionUpdate
) -> InsAgencyPlanCommission:
    comm = (
        db.query(InsAgencyPlanCommission)
        .filter(InsAgencyPlanCommission.id == commission_id, InsAgencyPlanCommission.tenant_id == tenant_id)
        .first()
    )
    if not comm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commission record not found.")
    changes = data.model_dump(exclude_unset=True)
    eff_from = changes.get("effective_from", comm.effective_from)
    eff_to = changes.get("effective_to", comm.effective_to)
    if eff_to and eff_from > eff_to:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="effective_from must be <= effective_to.")
    for field, val in changes.items():
        setattr(comm, field, val)
    comm.updated_at = utcnow_naive()
    log_audit(db, tenant_id, user_id, "UPDATE", "ins_agency_plan_commissions", comm.id, "Updated agency plan commission.")
    _commit_with_conflict_guard(db, "Commission conflicts with an existing record.")
    db.refresh(comm)
    return comm


def delete_commission(db: Session, tenant_id: UUID, user_id: UUID, commission_id: UUID) -> None:
    comm = (
        db.query(InsAgencyPlanCommission)
        .filter(InsAgencyPlanCommission.id == commission_id, InsAgencyPlanCommission.tenant_id == tenant_id)
        .first()
    )
    if not comm:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Commission record not found.")
    soft_delete_record(comm, user_id)
    log_audit(db, tenant_id, user_id, "DELETE", "ins_agency_plan_commissions", comm.id, "Soft-deleted agency plan commission.")
    db.commit()


def compare_plans(db: Session, tenant_id: UUID, payload) -> dict:
    """Compare 2-3 plans side-by-side using deterministic pricing and active cashless hospital count."""
    from sqlalchemy import func

    from app.models.insurance import InsCustomer, InsMember
    from app.services.insurance_quote_service import price_plan_from_db

    city_name = payload.city.strip() if payload.city and payload.city.strip() else None
    if not city_name and payload.member_ids:
        first_member = (
            db.query(InsMember)
            .filter(
                InsMember.id == payload.member_ids[0],
                InsMember.tenant_id == tenant_id,
                InsMember.deleted_at.is_(None),
            )
            .first()
        )
        if first_member:
            cust = (
                db.query(InsCustomer)
                .filter(
                    InsCustomer.id == first_member.customer_id,
                    InsCustomer.tenant_id == tenant_id,
                    InsCustomer.deleted_at.is_(None),
                )
                .first()
            )
            if cust and cust.city and cust.city.strip():
                city_name = cust.city.strip()

    hosp_q = db.query(InsHospitalNetwork).filter(
        InsHospitalNetwork.tenant_id == tenant_id,
        InsHospitalNetwork.is_active.is_(True),
        InsHospitalNetwork.is_cashless.is_(True),
        InsHospitalNetwork.deleted_at.is_(None),
    )
    if city_name:
        hosp_q = hosp_q.filter(func.lower(InsHospitalNetwork.city) == city_name.lower())
    cashless_count = int(hosp_q.count())

    items: list[dict] = []
    for pid in payload.plan_ids:
        plan = (
            db.query(InsPlan)
            .filter(
                InsPlan.id == pid,
                InsPlan.tenant_id == tenant_id,
                InsPlan.deleted_at.is_(None),
            )
            .first()
        )
        if not plan:
            items.append(
                {
                    "plan_id": pid,
                    "cashless_hospital_count": cashless_count,
                    "error": "Insurance plan not found.",
                }
            )
            continue

        base_item = {
            "plan_id": plan.id,
            "plan_code": plan.plan_code,
            "plan_name": plan.name,
            "plan_type": plan.plan_type,
            "status": plan.status,
            "room_rent_cap_percent": plan.room_rent_cap_percent,
            "icu_cap_percent": plan.icu_cap_percent,
            "copay_percent": plan.copay_percent,
            "copay_from_age": plan.copay_from_age,
            "deductible_amount": plan.deductible_amount,
            "initial_waiting_days": plan.initial_waiting_days,
            "ped_waiting_months": plan.ped_waiting_months,
            "specific_disease_waiting_months": plan.specific_disease_waiting_months,
            "cashless_hospital_count": cashless_count,
        }
        try:
            priced = price_plan_from_db(
                db,
                tenant_id=tenant_id,
                plan_id=plan.id,
                member_ids=payload.member_ids,
                city_tier=payload.city_tier,
                sum_insured=payload.sum_insured,
                tenure_years=payload.tenure_years,
                selected_rider_ids=payload.selected_rider_ids,
                as_of=payload.as_of,
            )
            base_item.update(
                {
                    "estimated_base_premium": priced["estimated_base_premium"],
                    "floater_discount": priced["floater_discount"],
                    "riders_total": priced["riders_total"],
                    "gst_amount": priced["gst_amount"],
                    "total_payable": priced["total_payable"],
                    "breakdown_json": priced["breakdown_json"],
                    "error": None,
                }
            )
        except HTTPException as exc:
            base_item["error"] = str(exc.detail)
        items.append(base_item)

    return {
        "city": city_name,
        "city_tier": payload.city_tier,
        "sum_insured": payload.sum_insured,
        "tenure_years": payload.tenure_years,
        "items": items,
    }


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
    """Paginated list of customers/policies enrolled in a Health Insurance plan (safe fields only)."""
    from app.models.insurance import InsCustomer, InsPolicy

    plan = (
        db.query(InsPlan)
        .filter(InsPlan.id == plan_id, InsPlan.tenant_id == tenant_id, InsPlan.deleted_at.is_(None))
        .first()
    )
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance plan not found.")

    q = (
        db.query(InsPolicy, InsCustomer)
        .join(InsCustomer, InsCustomer.id == InsPolicy.customer_id)
        .filter(
            InsPolicy.tenant_id == tenant_id,
            InsPolicy.plan_id == plan_id,
            InsPolicy.deleted_at.is_(None),
            InsCustomer.tenant_id == tenant_id,
            InsCustomer.deleted_at.is_(None),
        )
    )
    if status_filter:
        q = q.filter(InsPolicy.status == status_filter)
    if agency_id:
        q = q.filter(InsPolicy.agency_id == agency_id)
    if search and search.strip():
        term = f"%{search.strip()}%"
        q = q.filter(
            or_(
                InsCustomer.full_name.ilike(term),
                InsPolicy.policy_number.ilike(term),
            )
        )

    total = q.count()
    rows = q.order_by(InsPolicy.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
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
            "sum_insured": pol.sum_insured,
            "total_premium": pol.total_premium,
            "start_date": pol.start_date,
            "end_date": pol.end_date,
        }
        for pol, cust in rows
    ]
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages}
