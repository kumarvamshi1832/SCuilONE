from __future__ import annotations

import math
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.insurance import (
    InsCustomer,
    InsHospitalNetwork,
    InsMember,
    InsMemberCondition,
    InsPlan,
    InsPlanRequirement,
    InsPlanSuggestion,
)
from app.schemas.insurance_crm import InsMemberCreate
from app.schemas.insurance_day2 import (
    PortalInsConditionCreate,
    PortalInsMemberCreate,
    PortalInsRequirementCreate,
)
from app.services import insurance_crm_service as crm_svc
from app.services.audit_service import log_audit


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


def get_portal_ins_customer(db: Session, tenant_id: UUID, contact_id: UUID | None) -> InsCustomer:
    if not contact_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Portal account is not linked to an insurance customer profile.",
        )
    customer = (
        db.query(InsCustomer)
        .filter(InsCustomer.tenant_id == tenant_id, InsCustomer.contact_id == contact_id)
        .first()
    )
    if not customer:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No insurance customer profile is linked to this portal account.",
        )
    return customer


def create_portal_requirement(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    portal_user_id: UUID,
    payload: PortalInsRequirementCreate,
) -> InsPlanRequirement:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    deduped_ids = list(dict.fromkeys(payload.member_ids))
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
                status_code=status.HTTP_404_NOT_FOUND,
                detail="One or more insured members were not found.",
            )

    req = InsPlanRequirement(
        tenant_id=tenant_id,
        contact_id=customer.contact_id,
        customer_id=customer.id,
        deal_id=customer.deal_id,
        portal_user_id=portal_user_id,
        plan_type=payload.plan_type,
        sum_insured_wanted=payload.sum_insured_wanted,
        tenure_years=payload.tenure_years,
        city_tier=payload.city_tier,
        budget_max=payload.budget_max,
        member_ids=[str(mid) for mid in deduped_ids],
        notes=payload.notes,
        status="submitted",
    )
    db.add(req)
    db.flush()
    log_audit(
        db,
        tenant_id,
        None,
        "CREATE",
        "ins_plan_requirements",
        req.id,
        f"Portal user {portal_user_id} submitted insurance requirement ({req.plan_type}, si={req.sum_insured_wanted}).",
    )
    db.commit()
    db.refresh(req)
    return req


def list_portal_requirements(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    *,
    page: int = 1,
    page_size: int = 20,
) -> dict:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    query = (
        db.query(InsPlanRequirement)
        .filter(
            InsPlanRequirement.tenant_id == tenant_id,
            InsPlanRequirement.customer_id == customer.id,
        )
        .order_by(InsPlanRequirement.created_at.desc())
    )
    return _paginate(query, page, page_size)


def list_portal_members(db: Session, tenant_id: UUID, contact_id: UUID | None) -> list[dict]:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    members = (
        db.query(InsMember)
        .filter(InsMember.tenant_id == tenant_id, InsMember.customer_id == customer.id)
        .order_by(InsMember.created_at.asc())
        .all()
    )
    member_ids = [m.id for m in members]
    conds_by_member: dict[UUID, list[InsMemberCondition]] = {mid: [] for mid in member_ids}
    if member_ids:
        conds = (
            db.query(InsMemberCondition)
            .filter(
                InsMemberCondition.tenant_id == tenant_id,
                InsMemberCondition.member_id.in_(member_ids),
            )
            .order_by(InsMemberCondition.created_at.asc())
            .all()
        )
        for c in conds:
            conds_by_member[c.member_id].append(c)

    return [
        {
            "id": m.id,
            "customer_id": m.customer_id,
            "full_name": m.full_name,
            "relation": m.relation,
            "dob": m.dob,
            "gender": m.gender,
            "height_cm": m.height_cm,
            "weight_kg": m.weight_kg,
            "is_smoker": m.is_smoker,
            "conditions": conds_by_member.get(m.id, []),
            "created_at": m.created_at,
            "updated_at": m.updated_at,
        }
        for m in members
    ]


def create_portal_member(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    payload: PortalInsMemberCreate,
) -> dict:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    member = crm_svc.create_member(
        db,
        tenant_id,
        None,
        InsMemberCreate(
            customer_id=customer.id,
            full_name=payload.full_name,
            relation=payload.relation,
            dob=payload.dob,
            gender=payload.gender,
            height_cm=payload.height_cm,
            weight_kg=payload.weight_kg,
            is_smoker=payload.is_smoker,
        ),
    )
    return {
        "id": member.id,
        "customer_id": member.customer_id,
        "full_name": member.full_name,
        "relation": member.relation,
        "dob": member.dob,
        "gender": member.gender,
        "height_cm": member.height_cm,
        "weight_kg": member.weight_kg,
        "is_smoker": member.is_smoker,
        "conditions": [],
        "created_at": member.created_at,
        "updated_at": member.updated_at,
    }


def create_portal_member_condition(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    portal_user_id: UUID,
    member_id: UUID,
    payload: PortalInsConditionCreate,
) -> InsMemberCondition:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    member = (
        db.query(InsMember)
        .filter(
            InsMember.id == member_id,
            InsMember.tenant_id == tenant_id,
            InsMember.customer_id == customer.id,
        )
        .first()
    )
    if not member:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insured member not found.")

    cond = InsMemberCondition(
        tenant_id=tenant_id,
        member_id=member.id,
        condition_name=payload.condition_name,
        since_year=payload.since_year,
        on_medication=payload.on_medication,
        notes=payload.notes,
    )
    db.add(cond)
    db.flush()
    log_audit(
        db,
        tenant_id,
        None,
        "CREATE",
        "ins_member_conditions",
        cond.id,
        f"Portal user {portal_user_id} recorded medical disclosure for member {member.id}.",
    )
    db.commit()
    db.refresh(cond)
    return cond


def list_portal_suggestions(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    *,
    requirement_id: UUID | None = None,
) -> list[dict]:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    req_query = db.query(InsPlanRequirement).filter(
        InsPlanRequirement.tenant_id == tenant_id,
        InsPlanRequirement.customer_id == customer.id,
    )
    if requirement_id is not None:
        req = req_query.filter(InsPlanRequirement.id == requirement_id).first()
        if not req:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Insurance plan requirement not found.")
        req_ids = [req.id]
    else:
        req_ids = [r.id for r in req_query.all()]

    if not req_ids:
        return []

    suggestions = (
        db.query(InsPlanSuggestion)
        .filter(
            InsPlanSuggestion.tenant_id == tenant_id,
            InsPlanSuggestion.requirement_id.in_(req_ids),
        )
        .order_by(InsPlanSuggestion.created_at.desc())
        .all()
    )
    if not suggestions:
        return []

    plan_ids = list({s.plan_id for s in suggestions})
    plans_by_id = {
        p.id: p
        for p in db.query(InsPlan).filter(InsPlan.tenant_id == tenant_id, InsPlan.id.in_(plan_ids)).all()
    }

    hospitals: list[InsHospitalNetwork] = []
    if customer.city:
        hospitals = (
            db.query(InsHospitalNetwork)
            .filter(
                InsHospitalNetwork.tenant_id == tenant_id,
                InsHospitalNetwork.is_cashless.is_(True),
                InsHospitalNetwork.is_active.is_(True),
                InsHospitalNetwork.city.ilike(customer.city.strip()),
            )
            .order_by(InsHospitalNetwork.name.asc())
            .all()
        )

    out = []
    for s in suggestions:
        plan = plans_by_id.get(s.plan_id)
        if not plan:
            continue
        out.append(
            {
                "id": s.id,
                "requirement_id": s.requirement_id,
                "plan_id": s.plan_id,
                "estimated_base_premium": s.estimated_base_premium,
                "riders_total": s.riders_total,
                "floater_discount": s.floater_discount,
                "gst_amount": s.gst_amount,
                "total_payable": s.total_payable,
                "breakdown_json": s.breakdown_json,
                "staff_note": s.staff_note,
                "customer_decision": s.customer_decision,
                "plan": plan,
                "cashless_hospitals": hospitals,
                "created_at": s.created_at,
                "updated_at": s.updated_at,
            }
        )
    return out


def respond_to_suggestion(
    db: Session,
    tenant_id: UUID,
    contact_id: UUID | None,
    portal_user_id: UUID,
    suggestion_id: UUID,
    decision: str,
) -> dict:
    customer = get_portal_ins_customer(db, tenant_id, contact_id)
    row = (
        db.query(InsPlanSuggestion, InsPlanRequirement)
        .join(InsPlanRequirement, InsPlanRequirement.id == InsPlanSuggestion.requirement_id)
        .filter(
            InsPlanSuggestion.id == suggestion_id,
            InsPlanSuggestion.tenant_id == tenant_id,
            InsPlanRequirement.tenant_id == tenant_id,
            InsPlanRequirement.customer_id == customer.id,
        )
        .first()
    )
    if not row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan suggestion not found.")

    suggestion, req = row
    if req.status == "closed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot respond to a suggestion on a closed requirement.",
        )

    prev = suggestion.customer_decision
    suggestion.customer_decision = decision
    log_audit(
        db,
        tenant_id,
        None,
        "UPDATE",
        "ins_plan_suggestions",
        suggestion.id,
        f"Portal user {portal_user_id} updated suggestion decision ({prev} -> {decision}).",
    )
    db.commit()
    db.refresh(suggestion)

    items = list_portal_suggestions(db, tenant_id, contact_id, requirement_id=req.id)
    for item in items:
        if item["id"] == suggestion.id:
            return item
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Plan suggestion not found.")
