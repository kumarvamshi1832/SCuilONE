"""Motor Insurance Requirements, Deterministic Match Preview & Suggestions service."""
from __future__ import annotations

import math
import uuid
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.timeutils import utcnow_naive
from app.models.insurance import InsCustomer
from app.models.motor import MotorPlan, MotorPlanAddon, MotorPlanSuggestion, MotorRequirement
from app.schemas.motor import MotorRequirementCreate
from app.services.audit_service import log_audit
from app.services.motor_quote_service import price_motor_plan_from_db

TWO_DP = Decimal("0.01")


def _q2(val: Decimal) -> Decimal:
    return val.quantize(TWO_DP, rounding=ROUND_HALF_UP)


def _gen_number(prefix: str) -> str:
    return f"{prefix}-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


def _paginate(query, page: int, page_size: int) -> dict:
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    pages = max(1, math.ceil(total / page_size)) if total else 1
    return {"items": items, "total": total, "page": page, "page_size": page_size, "pages": pages}


def get_requirement(
    db: Session, tenant_id: UUID, requirement_id: UUID, *, customer_id: UUID | None = None
) -> MotorRequirement:
    q = db.query(MotorRequirement).filter(
        MotorRequirement.id == requirement_id,
        MotorRequirement.tenant_id == tenant_id,
        MotorRequirement.deleted_at.is_(None),
    )
    if customer_id is not None:
        q = q.filter(MotorRequirement.customer_id == customer_id)
    req = q.first()
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor requirement not found.")
    return req


def create_requirement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    payload: MotorRequirementCreate,
    *,
    source: str,
    customer_id_override: UUID | None = None,
) -> MotorRequirement:
    cust_id = customer_id_override or payload.customer_id
    if not cust_id:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="customer_id is required.")
    cust = (
        db.query(InsCustomer.id)
        .filter(InsCustomer.id == cust_id, InsCustomer.tenant_id == tenant_id, InsCustomer.deleted_at.is_(None))
        .first()
    )
    if not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance customer not found.")
    req = MotorRequirement(
        tenant_id=tenant_id,
        requirement_number=_gen_number("MREQ"),
        customer_id=cust_id,
        source=source,
        vehicle_type=payload.vehicle_type,
        fuel_type=payload.fuel_type,
        cover_type=payload.cover_type,
        registration_number=payload.registration_number.strip().upper() if payload.registration_number else None,
        make_model=payload.make_model.strip(),
        manufacturing_year=payload.manufacturing_year,
        engine_cc=payload.engine_cc,
        zone=payload.zone,
        expected_idv=_q2(payload.expected_idv),
        previous_ncb_percent=payload.previous_ncb_percent,
        notes=payload.notes,
        status="new",
        created_by_user_id=user_id,
    )
    db.add(req)
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "motor_requirements", req.id, f"Created motor requirement {req.requirement_number} (source={source}).")
    db.commit()
    db.refresh(req)
    return req


def list_requirements(
    db: Session,
    tenant_id: UUID,
    *,
    customer_id: UUID | None = None,
    status_filter: str | None = None,
    source_filter: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    q = db.query(MotorRequirement).filter(
        MotorRequirement.tenant_id == tenant_id,
        MotorRequirement.deleted_at.is_(None),
    )
    if customer_id is not None:
        q = q.filter(MotorRequirement.customer_id == customer_id)
    if status_filter:
        q = q.filter(MotorRequirement.status == status_filter)
    if source_filter:
        q = q.filter(MotorRequirement.source == source_filter)
    return _paginate(q.order_by(MotorRequirement.created_at.desc()), page, page_size)


def _score_motor_plan(db: Session, tenant_id: UUID, plan: MotorPlan, req: MotorRequirement) -> dict:
    score = 0
    reasons: list[str] = []
    if plan.vehicle_type == req.vehicle_type:
        score += 35
        reasons.append(f"Vehicle type '{plan.vehicle_type}' matched")
    if plan.cover_type == req.cover_type:
        score += 30
        reasons.append(f"Cover type '{plan.cover_type}' matched")
    quoted_base = quoted_gst = quoted_total = None
    quote_error = None
    try:
        q = price_motor_plan_from_db(
            db,
            tenant_id=tenant_id,
            plan_id=plan.id,
            vehicle_type=req.vehicle_type,
            fuel_type=req.fuel_type,
            engine_cc=req.engine_cc,
            manufacturing_year=req.manufacturing_year,
            zone=req.zone,
            idv_amount=_q2(Decimal(str(req.expected_idv))),
            ncb_percent=req.previous_ncb_percent,
        )
        quoted_base = q["taxable_amount"]
        quoted_gst = q["gst_amount"]
        quoted_total = q["total_payable"]
        score += 35
        reasons.append("Exact rate card match found")
    except HTTPException as exc:
        quote_error = str(exc.detail)
    return {
        "plan_id": plan.id,
        "plan_code": plan.plan_code,
        "plan_name": plan.name,
        "cover_type": plan.cover_type,
        "match_score": min(score, 100),
        "match_reasons": reasons,
        "quoted_base_premium": quoted_base,
        "quoted_gst_amount": quoted_gst,
        "quoted_total_premium": quoted_total,
        "quote_error": quote_error,
    }


def match_plans_for_requirement(db: Session, tenant_id: UUID, requirement_id: UUID) -> list[dict]:
    req = get_requirement(db, tenant_id, requirement_id)
    plans = (
        db.query(MotorPlan)
        .filter(MotorPlan.tenant_id == tenant_id, MotorPlan.status == "active", MotorPlan.is_active.is_(True), MotorPlan.deleted_at.is_(None))
        .all()
    )
    scored = [_score_motor_plan(db, tenant_id, p, req) for p in plans]
    scored.sort(key=lambda x: (-x["match_score"], str(x["quoted_total_premium"] or "999999999")))
    return scored


def suggest_plan_for_requirement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID,
    requirement_id: UUID,
    plan_id: UUID,
    *,
    valid_days: int = 30,
    selected_addon_ids: list[UUID] | None = None,
) -> MotorPlanSuggestion:
    req = get_requirement(db, tenant_id, requirement_id)
    plan = (
        db.query(MotorPlan)
        .filter(MotorPlan.id == plan_id, MotorPlan.tenant_id == tenant_id, MotorPlan.deleted_at.is_(None))
        .first()
    )
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor plan not found.")

    scored = _score_motor_plan(db, tenant_id, plan, req)
    quote = price_motor_plan_from_db(
        db,
        tenant_id=tenant_id,
        plan_id=plan.id,
        vehicle_type=req.vehicle_type,
        fuel_type=req.fuel_type,
        engine_cc=req.engine_cc,
        manufacturing_year=req.manufacturing_year,
        zone=req.zone,
        idv_amount=_q2(Decimal(str(req.expected_idv))),
        ncb_percent=req.previous_ncb_percent,
        selected_addon_ids=selected_addon_ids,
    )
    sug = MotorPlanSuggestion(
        tenant_id=tenant_id,
        requirement_id=req.id,
        plan_id=plan.id,
        customer_id=req.customer_id,
        quoted_base_premium=quote["taxable_amount"],
        quoted_gst_amount=quote["gst_amount"],
        quoted_total_premium=quote["total_payable"],
        match_score=scored["match_score"],
        match_reasons=scored["match_reasons"],
        status="suggested",
        expires_at=utcnow_naive() + timedelta(days=valid_days),
        suggested_by_user_id=user_id,
    )
    db.add(sug)
    if req.status == "new":
        req.status = "quoted"
        req.updated_at = utcnow_naive()
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "motor_plan_suggestions", sug.id, f"Suggested motor plan {plan.plan_code} for {req.requirement_number}.")
    db.commit()
    db.refresh(sug)
    return sug


def list_suggestions_for_requirement(
    db: Session, tenant_id: UUID, requirement_id: UUID, *, customer_id: UUID | None = None
) -> list[MotorPlanSuggestion]:
    get_requirement(db, tenant_id, requirement_id, customer_id=customer_id)
    return (
        db.query(MotorPlanSuggestion)
        .filter(
            MotorPlanSuggestion.tenant_id == tenant_id,
            MotorPlanSuggestion.requirement_id == requirement_id,
            MotorPlanSuggestion.deleted_at.is_(None),
        )
        .order_by(MotorPlanSuggestion.created_at.desc())
        .all()
    )


def decide_suggestion(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    suggestion_id: UUID,
    decision: str,
    decline_reason: str | None = None,
    *,
    customer_id: UUID | None = None,
) -> MotorPlanSuggestion:
    q = db.query(MotorPlanSuggestion).filter(
        MotorPlanSuggestion.id == suggestion_id,
        MotorPlanSuggestion.tenant_id == tenant_id,
        MotorPlanSuggestion.deleted_at.is_(None),
    )
    if customer_id is not None:
        q = q.filter(MotorPlanSuggestion.customer_id == customer_id)
    sug = q.first()
    if not sug:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Motor suggestion not found.")
    if sug.status != "suggested":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Suggestion is already '{sug.status}'.")
    now = utcnow_naive()
    if decision == "accepted" and sug.expires_at is not None and sug.expires_at < now:
        sug.status = "expired"
        sug.updated_at = now
        db.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Suggestion has expired and cannot be accepted.")
    if decision == "declined":
        reason = (decline_reason or "").strip()
        if not reason:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="decline_reason is required when declining a suggestion.")
        sug.decline_reason = reason
    else:
        sug.decline_reason = None
        req = get_requirement(db, tenant_id, sug.requirement_id)
        if req.status in ("new", "quoted"):
            req.status = "converted"
            req.updated_at = now
    sug.status = decision
    sug.decided_at = now
    sug.updated_at = now
    log_audit(db, tenant_id, user_id, "UPDATE", "motor_plan_suggestions", sug.id, f"Motor suggestion decision: {decision}.")
    db.commit()
    db.refresh(sug)
    return sug


def compare_requirement_suggestions(
    db: Session, tenant_id: UUID, requirement_id: UUID, *, customer_id: UUID | None = None
) -> dict:
    req = get_requirement(db, tenant_id, requirement_id, customer_id=customer_id)
    suggestions = (
        db.query(MotorPlanSuggestion)
        .filter(
            MotorPlanSuggestion.tenant_id == tenant_id,
            MotorPlanSuggestion.requirement_id == req.id,
            MotorPlanSuggestion.deleted_at.is_(None),
        )
        .order_by(MotorPlanSuggestion.quoted_total_premium.asc(), MotorPlanSuggestion.created_at.desc())
        .all()
    )
    if not suggestions:
        return {"requirement_id": str(req.id), "items": []}

    plan_ids = list({s.plan_id for s in suggestions})
    plans_by_id = {
        p.id: p for p in db.query(MotorPlan).filter(MotorPlan.tenant_id == tenant_id, MotorPlan.id.in_(plan_ids)).all()
    }
    addons_count_by_plan: dict[UUID, int] = {}
    for a in (
        db.query(MotorPlanAddon.plan_id)
        .filter(MotorPlanAddon.tenant_id == tenant_id, MotorPlanAddon.plan_id.in_(plan_ids), MotorPlanAddon.is_active.is_(True), MotorPlanAddon.deleted_at.is_(None))
        .all()
    ):
        addons_count_by_plan[a[0]] = addons_count_by_plan.get(a[0], 0) + 1

    items = []
    for s in suggestions:
        p = plans_by_id.get(s.plan_id)
        if not p:
            continue
        items.append(
            {
                "suggestion_id": str(s.id),
                "plan_id": str(p.id),
                "plan_code": p.plan_code,
                "plan_name": p.name,
                "vehicle_type": p.vehicle_type,
                "cover_type": p.cover_type,
                "compulsory_deductible": str(p.compulsory_deductible),
                "zero_dep_available": bool(p.zero_dep_available),
                "pa_owner_driver_cover": str(p.pa_owner_driver_cover),
                "addons_count": addons_count_by_plan.get(p.id, 0),
                "status": s.status,
                "match_score": s.match_score,
                "match_reasons": s.match_reasons or [],
                "expires_at": s.expires_at.isoformat() if s.expires_at else None,
                "quoted_base_premium": str(s.quoted_base_premium),
                "quoted_gst_amount": str(s.quoted_gst_amount),
                "quoted_total_premium": str(s.quoted_total_premium),
            }
        )
    return {"requirement_id": str(req.id), "items": items}
