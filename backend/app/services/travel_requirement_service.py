"""Travel Insurance Requirements, Deterministic Match Preview & Suggestions service."""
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
from app.models.travel import TrvPlan, TrvPlanSuggestion, TrvRequirement
from app.schemas.travel import TrvRequirementCreate
from app.services.audit_service import log_audit
from app.services.travel_quote_service import price_travel_plan_from_db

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


def get_requirement(db: Session, tenant_id: UUID, requirement_id: UUID, *, customer_id: UUID | None = None) -> TrvRequirement:
    q = db.query(TrvRequirement).filter(
        TrvRequirement.id == requirement_id, TrvRequirement.tenant_id == tenant_id, TrvRequirement.deleted_at.is_(None)
    )
    if customer_id is not None:
        q = q.filter(TrvRequirement.customer_id == customer_id)
    req = q.first()
    if not req:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel requirement not found.")
    return req


def create_requirement(
    db: Session,
    tenant_id: UUID,
    user_id: UUID | None,
    payload: TrvRequirementCreate,
    *,
    source: str,
    customer_id_override: UUID | None = None,
) -> TrvRequirement:
    cust_id = customer_id_override or payload.customer_id
    if not cust_id:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="customer_id is required.")
    if payload.trip_end_date < payload.trip_start_date:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="trip_end_date cannot be before trip_start_date.")
    cust = db.query(InsCustomer.id).filter(InsCustomer.id == cust_id, InsCustomer.tenant_id == tenant_id, InsCustomer.deleted_at.is_(None)).first()
    if not cust:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance customer not found.")
    req = TrvRequirement(
        tenant_id=tenant_id,
        requirement_number=_gen_number("TREQ"),
        source=source,
        customer_id=cust_id,
        trip_type=payload.trip_type,
        region=payload.region,
        destination_country=payload.destination_country.strip(),
        trip_start_date=payload.trip_start_date,
        trip_end_date=payload.trip_end_date,
        traveler_count=len(payload.traveler_ages),
        traveler_ages=list(payload.traveler_ages),
        expected_sum_insured=_q2(payload.expected_sum_insured),
        notes=payload.notes,
        status="new",
        created_by_user_id=user_id,
    )
    db.add(req)
    db.flush()
    log_audit(db, tenant_id, user_id, "CREATE", "trv_requirements", req.id, f"Created travel requirement {req.requirement_number} (source={source}).")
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
    q = db.query(TrvRequirement).filter(TrvRequirement.tenant_id == tenant_id, TrvRequirement.deleted_at.is_(None))
    if customer_id is not None:
        q = q.filter(TrvRequirement.customer_id == customer_id)
    if status_filter:
        q = q.filter(TrvRequirement.status == status_filter)
    if source_filter:
        q = q.filter(TrvRequirement.source == source_filter)
    return _paginate(q.order_by(TrvRequirement.created_at.desc()), page, page_size)


def _score_travel_plan(db: Session, tenant_id: UUID, plan: TrvPlan, req: TrvRequirement) -> dict:
    score = 0
    reasons: list[str] = []
    if plan.trip_type == req.trip_type:
        score += 25
        reasons.append(f"Trip type '{plan.trip_type}' matched")
    if plan.region == req.region:
        score += 25
        reasons.append(f"Region '{plan.region}' matched")
    if req.region == "schengen" and plan.schengen_compliant:
        score += 15
        reasons.append("Schengen compliant")
    elif Decimal(str(plan.sum_insured_amount)) >= Decimal(str(req.expected_sum_insured)):
        score += 15
        reasons.append("Sum insured meets or exceeds requirement")

    quoted_base = quoted_gst = quoted_total = None
    quote_error = None
    try:
        q = price_travel_plan_from_db(
            db, tenant_id=tenant_id, plan_id=plan.id,
            trip_type=req.trip_type, region=req.region,
            trip_start_date=req.trip_start_date, trip_end_date=req.trip_end_date,
            traveler_ages=list(req.traveler_ages or []),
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
        "region": plan.region,
        "trip_type": plan.trip_type,
        "schengen_compliant": bool(plan.schengen_compliant),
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
        db.query(TrvPlan)
        .filter(TrvPlan.tenant_id == tenant_id, TrvPlan.status == "active", TrvPlan.is_active.is_(True), TrvPlan.deleted_at.is_(None))
        .all()
    )
    scored = [_score_travel_plan(db, tenant_id, p, req) for p in plans]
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
) -> TrvPlanSuggestion:
    req = get_requirement(db, tenant_id, requirement_id)
    plan = db.query(TrvPlan).filter(TrvPlan.id == plan_id, TrvPlan.tenant_id == tenant_id, TrvPlan.deleted_at.is_(None)).first()
    if not plan:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel plan not found.")

    scored = _score_travel_plan(db, tenant_id, plan, req)
    quote = price_travel_plan_from_db(
        db, tenant_id=tenant_id, plan_id=plan.id,
        trip_type=req.trip_type, region=req.region,
        trip_start_date=req.trip_start_date, trip_end_date=req.trip_end_date,
        traveler_ages=list(req.traveler_ages or []),
        selected_addon_ids=selected_addon_ids,
    )
    sug = TrvPlanSuggestion(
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
    log_audit(db, tenant_id, user_id, "CREATE", "trv_plan_suggestions", sug.id, f"Suggested travel plan {plan.plan_code} for {req.requirement_number}.")
    db.commit()
    db.refresh(sug)
    return sug


def list_suggestions_for_requirement(
    db: Session, tenant_id: UUID, requirement_id: UUID, *, customer_id: UUID | None = None
) -> list[TrvPlanSuggestion]:
    get_requirement(db, tenant_id, requirement_id, customer_id=customer_id)
    return (
        db.query(TrvPlanSuggestion)
        .filter(TrvPlanSuggestion.tenant_id == tenant_id, TrvPlanSuggestion.requirement_id == requirement_id, TrvPlanSuggestion.deleted_at.is_(None))
        .order_by(TrvPlanSuggestion.created_at.desc())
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
) -> TrvPlanSuggestion:
    q = db.query(TrvPlanSuggestion).filter(
        TrvPlanSuggestion.id == suggestion_id, TrvPlanSuggestion.tenant_id == tenant_id, TrvPlanSuggestion.deleted_at.is_(None)
    )
    if customer_id is not None:
        q = q.filter(TrvPlanSuggestion.customer_id == customer_id)
    sug = q.first()
    if not sug:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Travel suggestion not found.")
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
    log_audit(db, tenant_id, user_id, "UPDATE", "trv_plan_suggestions", sug.id, f"Travel suggestion decision: {decision}.")
    db.commit()
    db.refresh(sug)
    return sug
