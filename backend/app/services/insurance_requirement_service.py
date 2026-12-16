"""Service layer for staff Health Insurance plan requirements & suggestions (Checkpoint 2.3b)."""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.insurance import (
    InsCustomer,
    InsMember,
    InsPlanRequirement,
    InsPlanRider,
    InsPlanSuggestion,
)
from app.schemas.insurance_day2 import (
    InsPlanRequirementCreate,
    InsPlanRequirementUpdate,
    InsPlanSuggestRequest,
)
from app.services.audit_service import log_audit
from app.services.insurance_quote_service import match_active_plans_from_db, price_plan_from_db


def _json_safe(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (UUID, date, datetime)):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    return value


def _paginate(query, page: int, page_size: int) -> dict:
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    pages = max(1, math.ceil(total / page_size)) if total else 1
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": pages,
    }


def _validate_customer_and_members(
    db: Session,
    tenant_id: UUID,
    customer_id: UUID,
    member_ids: list[UUID],
) -> tuple[InsCustomer, list[str]]:
    customer = (
        db.query(InsCustomer)
        .filter(InsCustomer.id == customer_id, InsCustomer.tenant_id == tenant_id)
        .first()
    )
    if not customer:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance customer not found.")

    deduped_ids = list(dict.fromkeys(member_ids))
    if deduped_ids:
        members = (
            db.query(InsMember)
            .filter(
                InsMember.tenant_id == tenant_id,
                InsMember.customer_id == customer.id,
                InsMember.id.in_(deduped_ids),
            )
            .all()
        )
        found = {m.id for m in members}
        missing = [str(mid) for mid in deduped_ids if mid not in found]
        if missing:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Members do not belong to customer or tenant: {', '.join(missing)}",
            )

    return customer, [str(mid) for mid in deduped_ids]


def list_requirements(
    db: Session,
    tenant_id: UUID,
    *,
    status_filter: str | None = None,
    customer_id: UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    query = db.query(InsPlanRequirement).filter(InsPlanRequirement.tenant_id == tenant_id)
    if status_filter:
        query = query.filter(InsPlanRequirement.status == status_filter)
    if customer_id:
        query = query.filter(InsPlanRequirement.customer_id == customer_id)
    query = query.order_by(InsPlanRequirement.created_at.desc())
    return _paginate(query, page, page_size)


def get_requirement(db: Session, tenant_id: UUID, requirement_id: UUID) -> InsPlanRequirement:
    req = (
        db.query(InsPlanRequirement)
        .filter(InsPlanRequirement.id == requirement_id, InsPlanRequirement.tenant_id == tenant_id)
        .first()
    )
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance plan requirement not found.")
    return req


def create_requirement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    payload: InsPlanRequirementCreate,
) -> InsPlanRequirement:
    customer, member_id_strs = _validate_customer_and_members(
        db, tenant_id, payload.customer_id, payload.member_ids
    )
    req = InsPlanRequirement(
        tenant_id=tenant_id,
        contact_id=customer.contact_id,
        customer_id=customer.id,
        deal_id=customer.deal_id,
        portal_user_id=None,
        plan_type=payload.plan_type,
        sum_insured_wanted=payload.sum_insured_wanted,
        tenure_years=payload.tenure_years,
        city_tier=payload.city_tier,
        budget_max=payload.budget_max,
        member_ids=member_id_strs,
        notes=payload.notes,
        status="submitted",
    )
    db.add(req)
    db.flush()
    log_audit(
        db,
        tenant_id,
        user_id,
        "CREATE",
        "ins_plan_requirements",
        req.id,
        f"Created insurance requirement ({req.plan_type}, tier={req.city_tier}, si={req.sum_insured_wanted})",
    )
    db.commit()
    db.refresh(req)
    return req


def update_requirement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    requirement_id: UUID,
    payload: InsPlanRequirementUpdate,
) -> InsPlanRequirement:
    req = get_requirement(db, tenant_id, requirement_id)
    if req.status == "closed":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot edit a closed requirement.")

    data = payload.model_dump(exclude_unset=True)
    if "member_ids" in data:
        _, member_id_strs = _validate_customer_and_members(
            db, tenant_id, req.customer_id, data["member_ids"] or []
        )
        req.member_ids = member_id_strs
        data.pop("member_ids")

    for field, val in data.items():
        setattr(req, field, val)

    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_plan_requirements",
        req.id,
        f"Updated insurance requirement ({req.plan_type}, status={req.status})",
    )
    db.commit()
    db.refresh(req)
    return req


def match_preview(
    db: Session,
    tenant_id: UUID,
    requirement_id: UUID,
    *,
    rider_ids: list[UUID] | None = None,
) -> list[dict]:
    req = get_requirement(db, tenant_id, requirement_id)
    member_uuids = [UUID(str(mid)) for mid in (req.member_ids or [])]
    if not member_uuids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Requirement must include at least one insured member for plan matching.",
        )

    matches = match_active_plans_from_db(
        db,
        tenant_id=tenant_id,
        plan_type=req.plan_type,
        member_ids=member_uuids,
        city_tier=req.city_tier,
        sum_insured=Decimal(str(req.sum_insured_wanted)),
        tenure_years=req.tenure_years,
        budget_max=Decimal(str(req.budget_max)) if req.budget_max is not None else None,
        selected_rider_ids=set(rider_ids) if rider_ids else None,
    )
    return [
        {
            "plan_id": m["plan_id"],
            "plan_code": m["plan_code"],
            "plan_name": m["plan_name"],
            "plan_type": m["plan_type"],
            "estimated_base_premium": m["estimated_base_premium"],
            "floater_discount": m["floater_discount"],
            "riders_total": m["riders_total"],
            "gst_amount": m["gst_amount"],
            "total_payable": m["total_payable"],
            "breakdown_json": _json_safe(m["breakdown_json"]),
        }
        for m in matches
    ]


def suggest_plan(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    requirement_id: UUID,
    payload: InsPlanSuggestRequest,
) -> InsPlanSuggestion:
    req = get_requirement(db, tenant_id, requirement_id)
    if req.status not in ("submitted", "matched", "quoted"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot suggest plan when requirement status is '{req.status}'.",
        )

    existing = (
        db.query(InsPlanSuggestion)
        .filter(
            InsPlanSuggestion.tenant_id == tenant_id,
            InsPlanSuggestion.requirement_id == req.id,
            InsPlanSuggestion.plan_id == payload.plan_id,
        )
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A suggestion for this plan already exists on this requirement.",
        )

    requested_riders = list(dict.fromkeys(payload.rider_ids or []))
    if requested_riders:
        active_riders = (
            db.query(InsPlanRider)
            .filter(
                InsPlanRider.tenant_id == tenant_id,
                InsPlanRider.plan_id == payload.plan_id,
                InsPlanRider.id.in_(requested_riders),
                InsPlanRider.is_active.is_(True),
            )
            .all()
        )
        active_ids = {r.id for r in active_riders}
        invalid_riders = [str(rid) for rid in requested_riders if rid not in active_ids]
        if invalid_riders:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Rider(s) {', '.join(invalid_riders)} are not active riders of the selected plan.",
            )

    member_uuids = [UUID(str(mid)) for mid in (req.member_ids or [])]
    quote = price_plan_from_db(
        db,
        tenant_id=tenant_id,
        plan_id=payload.plan_id,
        member_ids=member_uuids,
        city_tier=req.city_tier,
        sum_insured=Decimal(str(req.sum_insured_wanted)),
        tenure_years=req.tenure_years,
        selected_rider_ids=set(requested_riders) if requested_riders else None,
    )

    suggestion = InsPlanSuggestion(
        tenant_id=tenant_id,
        requirement_id=req.id,
        plan_id=payload.plan_id,
        suggested_by_user_id=user_id,
        estimated_base_premium=quote["estimated_base_premium"],
        riders_total=quote["riders_total"],
        floater_discount=quote["floater_discount"],
        gst_amount=quote["gst_amount"],
        total_payable=quote["total_payable"],
        breakdown_json=_json_safe(quote["breakdown_json"]),
        staff_note=payload.staff_note,
        customer_decision="pending",
        valid_until=utcnow_naive() + timedelta(days=30),
    )
    db.add(suggestion)

    prev_status = req.status
    if req.status == "submitted":
        req.status = "matched"
    req.status = "quoted"

    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A suggestion for this plan already exists on this requirement.",
        )

    log_audit(
        db,
        tenant_id,
        user_id,
        "CREATE",
        "ins_plan_suggestions",
        suggestion.id,
        f"Suggested plan {payload.plan_id} for requirement {req.id} (status {prev_status} -> {req.status}, total={suggestion.total_payable})",
    )
    db.commit()
    db.refresh(suggestion)
    return suggestion


def close_requirement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    requirement_id: UUID,
) -> InsPlanRequirement:
    req = get_requirement(db, tenant_id, requirement_id)
    if req.status != "quoted":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot close requirement from status '{req.status}'; must be 'quoted'.",
        )
    req.status = "closed"
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_plan_requirements",
        req.id,
        "Closed insurance requirement (quoted -> closed).",
    )
    db.commit()
    db.refresh(req)
    return req


def list_suggestions(db: Session, tenant_id: UUID, requirement_id: UUID) -> list[InsPlanSuggestion]:
    req = get_requirement(db, tenant_id, requirement_id)
    return (
        db.query(InsPlanSuggestion)
        .filter(
            InsPlanSuggestion.tenant_id == tenant_id,
            InsPlanSuggestion.requirement_id == req.id,
        )
        .order_by(InsPlanSuggestion.created_at.desc())
        .all()
    )


def record_suggestion_decision(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    suggestion_id: UUID,
    decision: str,
) -> InsPlanSuggestion:
    suggestion = (
        db.query(InsPlanSuggestion)
        .filter(
            InsPlanSuggestion.id == suggestion_id,
            InsPlanSuggestion.tenant_id == tenant_id,
            InsPlanSuggestion.deleted_at.is_(None),
        )
        .first()
    )
    if not suggestion:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan suggestion not found.")

    if decision == "interested" and suggestion.valid_until and utcnow_naive() > suggestion.valid_until:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This quote has expired and can no longer be accepted.",
        )

    prev = suggestion.customer_decision
    suggestion.customer_decision = decision
    log_audit(
        db,
        tenant_id,
        user_id,
        "UPDATE",
        "ins_plan_suggestions",
        suggestion.id,
        f"Staff recorded customer decision ({prev} -> {decision}) on suggestion {suggestion.id}.",
    )
    db.commit()
    db.refresh(suggestion)
    return suggestion
